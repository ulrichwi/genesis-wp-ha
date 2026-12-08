"""Opt-in writes of three controller settings, only ever against the loopback emulator."""

from __future__ import annotations

import asyncio

import pytest

from custom_components.genesis_wp.const import CONF_ALLOW_SETTINGS_WRITE
from custom_components.genesis_wp.const import CONF_MODEL
from custom_components.genesis_wp.const import CONF_ROOM_TEMPERATURE_ENTITY
from custom_components.genesis_wp.const import DOMAIN
from custom_components.genesis_wp.const import HC2_RETURN_DEFAULTS
from custom_components.genesis_wp.settings_write import setting_option_key
from custom_components.genesis_wp.settings_write import settings_for_model
from genesis_wp import GenesisWriteLimitError
from genesis_wp import const as c
from genesis_wp import write_guard
from homeassistant.auth.const import GROUP_ID_ADMIN
from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.const import UnitOfTemperature
from homeassistant.core import Context
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .harness import OWNER_PLANT_615
from .harness import PROFILE_615
from .helpers import entry_data
from .test_options import setup_with_options

ROOM = c.ATTR_HOLDING_COMFORT_WHEEL_SETTING
START = c.ATTR_HOLDING_START_TEMPERATURE_TAP_WATER
STOP = c.ATTR_HOLDING_STOP_TEMPERATURE_TAP_WATER
T34 = c.ATTR_INPUT_ROOM_TEMPERATURE_SENSOR
OPT_IN = {
    CONF_ALLOW_SETTINGS_WRITE: True,
    **{setting_option_key(register): True for register in (ROOM, START, STOP)},
}


def hot_water_climate_id(hass, entry) -> str | None:
    """Entity ID of the hot water start/stop climate entity, when enabled."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    return er.async_get(hass).async_get_entity_id(
        "climate", DOMAIN, f"{coordinator.unique_id(START)}_climate"
    )


def room_climate_id(hass, entry) -> str | None:
    """Entity ID of the room set point climate entity, when enabled."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    return er.async_get(hass).async_get_entity_id(
        "climate", DOMAIN, f"{coordinator.unique_id(ROOM)}_climate"
    )


async def user_context(hass) -> Context:
    user = await hass.auth.async_create_user("test-user", group_ids=[GROUP_ID_ADMIN])
    return Context(user_id=user.id)


async def set_range(hass, entity_id, low, high, context=None):
    await hass.services.async_call(
        "climate",
        "set_temperature",
        {"entity_id": entity_id, "target_temp_low": low, "target_temp_high": high},
        blocking=True,
        context=context or await user_context(hass),
    )


async def set_temperature(hass, entity_id, temperature, context=None):
    await hass.services.async_call(
        "climate",
        "set_temperature",
        {"entity_id": entity_id, "temperature": temperature},
        blocking=True,
        context=context or await user_context(hass),
    )


def state_changes(hass, entity_id) -> list:
    """Collect the state_changed events of ``entity_id`` from now on."""
    events = []
    hass.bus.async_listen(
        EVENT_STATE_CHANGED,
        lambda event: events.append(event) if event.data["entity_id"] == entity_id else None,
    )
    return events


async def owner_plant(hass, start_emulator, options=OPT_IN, **emulator_options):
    emu = await start_emulator(PROFILE_615, capabilities=OWNER_PLANT_615, **emulator_options)
    entry = await setup_with_options(hass, emu, options)
    return emu, entry


def writes(emu):
    return [(r.function_code, r.address, r.values) for r in emu.writes]


async def test_opt_in_off_creates_no_write_entity_and_stays_read_only(hass, start_emulator):
    emu, entry = await owner_plant(hass, start_emulator, options={})
    assert hot_water_climate_id(hass, entry) is None
    assert room_climate_id(hass, entry) is None
    client = hass.data[DOMAIN][entry.entry_id].thermia
    assert client.read_only is True
    assert client.writable_registers is None
    assert emu.writes == []


async def test_global_opt_in_without_selected_settings_stays_read_only(hass, start_emulator):
    emu, entry = await owner_plant(
        hass, start_emulator, options={CONF_ALLOW_SETTINGS_WRITE: True}
    )
    assert hot_water_climate_id(hass, entry) is None
    assert room_climate_id(hass, entry) is None
    client = hass.data[DOMAIN][entry.entry_id].thermia
    assert client.read_only is True
    assert client.writable_registers is None
    assert emu.writes == []


async def test_opt_in_creates_room_and_hot_water_climates(hass, start_emulator, caplog):
    emu, entry = await owner_plant(hass, start_emulator)
    coordinator = hass.data[DOMAIN][entry.entry_id]
    client = coordinator.thermia
    assert client.read_only is False
    assert client.writable_registers == frozenset((ROOM, START, STOP))
    assert client.write_history is not None
    room_id = room_climate_id(hass, entry)
    hot_water_id = hot_water_climate_id(hass, entry)
    assert room_id is not None and hot_water_id is not None
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert {e.domain for e in entities} == {"binary_sensor", "sensor", "climate"}
    climates = [e for e in entities if e.domain == "climate"]
    assert len(climates) == 2
    assert all(e.entity_category is None for e in climates)  # primary controls, not hidden under Configuration

    room = hass.states.get(room_id)
    assert room.state == "heat"
    assert float(room.attributes["temperature"]) == 20.5
    assert room.attributes["hvac_modes"] == ["heat"]
    assert (room.attributes["min_temp"], room.attributes["max_temp"]) == (10.0, 30.0)
    assert room.attributes["target_temp_step"] == 0.5
    assert room.attributes["controls"] == ["holding_5"]
    if not coordinator.has_value(T34):
        assert room.attributes["current_temperature"] is None  # never a coerced 0

    hot_water = hass.states.get(hot_water_id)
    assert hot_water.state == "heat"
    assert (hot_water.attributes["target_temp_low"], hot_water.attributes["target_temp_high"]) == (40.0, 57.0)
    assert hot_water.attributes["current_temperature"] == coordinator.data[
        c.ATTR_INPUT_TAP_WATER_WEIGHTED_TEMPERATURE
    ]
    assert hot_water.attributes["current_temperature"] is not None
    assert (hot_water.attributes["min_temp"], hot_water.attributes["max_temp"]) == (25.0, 65.0)
    assert hot_water.attributes["controls"] == ["holding_22", "holding_23"]
    assert emu.writes == []

    climate_component = hass.data["climate"]
    room_entity = climate_component.get_entity(room_id)
    hot_water_entity = climate_component.get_entity(hot_water_id)
    assert room_entity is not None and hot_water_entity is not None
    deprecated_temperature_warnings = [
        record for record in caplog.records
        if any(
            name in record.getMessage().lower()
            for name in ("temperature_unit", "current_temperature", "target_temperature")
        )
    ]
    assert not deprecated_temperature_warnings
    if hasattr(room_entity, "native_temperature_unit"):
        assert room_entity.native_temperature_unit == UnitOfTemperature.CELSIUS
        assert room_entity.native_target_temperature == 20.5
        assert room_entity.native_current_temperature == room.attributes[
            "current_temperature"
        ]
        assert hot_water_entity.native_current_temperature == hot_water.attributes[
            "current_temperature"
        ]
        assert hot_water_entity.native_target_temperature_low == 40.0
        assert hot_water_entity.native_target_temperature_high == 57.0
    else:
        assert room_entity.temperature_unit == UnitOfTemperature.CELSIUS
        assert room_entity.target_temperature == 20.5
        assert room_entity.current_temperature == room.attributes[
            "current_temperature"
        ]
        assert hot_water_entity.current_temperature == hot_water.attributes[
            "current_temperature"
        ]
        assert hot_water_entity.target_temperature_low == 40.0
        assert hot_water_entity.target_temperature_high == 57.0


async def test_hot_water_climate_needs_the_module(hass, start_emulator):
    entry = await setup_with_options(hass, await start_emulator(PROFILE_615), OPT_IN)  # hot water absent
    assert hot_water_climate_id(hass, entry) is None
    assert room_climate_id(hass, entry) is not None


async def test_old_number_entities_are_removed(hass, start_emulator):
    emu = await start_emulator(PROFILE_615, capabilities=OWNER_PLANT_615)
    entry = MockConfigEntry(domain=DOMAIN, data=entry_data(emu), options=OPT_IN)
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    old = registry.async_get_or_create(
        "number", DOMAIN, f"{entry.entry_id}_holding_22_number", config_entry=entry
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert registry.async_get(old.entity_id) is None
    assert hot_water_climate_id(hass, entry) is not None
    assert emu.writes == []


async def test_options_enable_only_selected_model_register(hass, start_emulator):
    emu = await start_emulator(PROFILE_615, capabilities=OWNER_PLANT_615)
    entry = await setup_with_options(hass, emu, {})

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {**HC2_RETURN_DEFAULTS, CONF_ALLOW_SETTINGS_WRITE: True},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "write_access"
    fields = {str(key): key for key in result["data_schema"].schema}
    offered = set(fields)
    assert offered == {
        setting_option_key(register)
        for register in settings_for_model(entry.data[CONF_MODEL])
    } | {CONF_ROOM_TEMPERATURE_ENTITY}
    assert all(field.default() is False for name, field in fields.items() if name != CONF_ROOM_TEMPERATURE_ENTITY)

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {setting_option_key(ROOM): True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    client = hass.data[DOMAIN][entry.entry_id].thermia
    assert client.writable_registers == frozenset((ROOM,))
    assert hot_water_climate_id(hass, entry) is None
    room_id = room_climate_id(hass, entry)
    assert room_id is not None
    await set_temperature(hass, room_id, 21.5)
    assert writes(emu) == [(6, 5, (2150,))]

    with pytest.raises(HomeAssistantError):
        await hass.data[DOMAIN][entry.entry_id].async_write_setting(START, 42.0)
    assert writes(emu) == [(6, 5, (2150,))]


async def test_automation_context_is_rejected_without_writing(hass, start_emulator):
    emu, entry = await owner_plant(hass, start_emulator)

    with pytest.raises(HomeAssistantError):
        await set_temperature(hass, room_climate_id(hass, entry), 21.5, context=Context())

    assert emu.writes == []


async def test_rapid_changes_write_only_the_final_value(hass, start_emulator):
    emu, entry = await owner_plant(hass, start_emulator)
    user = await hass.auth.async_create_user("test-user", group_ids=[GROUP_ID_ADMIN])
    entity_id = room_climate_id(hass, entry)
    context = Context(user_id=user.id)

    await asyncio.gather(
        set_temperature(hass, entity_id, 21.0, context),
        set_temperature(hass, entity_id, 21.5, context),
        set_temperature(hass, entity_id, 22.0, context),
    )

    assert writes(emu) == [(6, 5, (2200,))]
    assert float(hass.states.get(entity_id).attributes["temperature"]) == 22.0


async def test_shutdown_cancels_a_debounced_setting_write(hass, start_emulator):
    emu, entry = await owner_plant(hass, start_emulator)
    coordinator = hass.data[DOMAIN][entry.entry_id]
    request = asyncio.create_task(coordinator.async_request_write_setting(ROOM, 21.0))

    await asyncio.sleep(0)
    await coordinator.async_shutdown()

    with pytest.raises(asyncio.CancelledError):
        await request
    assert emu.writes == []


async def test_shutdown_waits_for_a_setting_write_already_in_flight(
    hass, start_emulator, monkeypatch
):
    emu, entry = await owner_plant(hass, start_emulator)
    coordinator = hass.data[DOMAIN][entry.entry_id]
    started = asyncio.Event()
    release = asyncio.Event()
    written = []

    async def write_setting(register, value):
        started.set()
        await release.wait()
        written.append((register, value))

    monkeypatch.setattr(coordinator, "async_write_setting", write_setting)
    request = asyncio.create_task(coordinator.async_request_write_setting(ROOM, 21.0))
    await asyncio.wait_for(started.wait(), timeout=2.0)

    shutdown = asyncio.create_task(coordinator.async_shutdown())
    await asyncio.sleep(0)
    assert not shutdown.done()

    release.set()
    await shutdown
    await request

    assert written == [(ROOM, 21.0)]
    assert emu.writes == []


async def test_shutdown_does_not_start_queued_write_after_current_write(
    hass, start_emulator, monkeypatch
):
    emu, entry = await owner_plant(hass, start_emulator)
    coordinator = hass.data[DOMAIN][entry.entry_id]
    started = asyncio.Event()
    release = asyncio.Event()
    written = []

    async def write_setting(register, value):
        started.set()
        await release.wait()
        written.append((register, value))

    monkeypatch.setattr(coordinator, "async_write_setting", write_setting)
    first_request = asyncio.create_task(coordinator.async_request_write_setting(ROOM, 21.0))
    await asyncio.wait_for(started.wait(), timeout=2.0)
    second_request = asyncio.create_task(coordinator.async_request_write_setting(ROOM, 21.5))
    pending = coordinator._pending_setting_writes[ROOM]
    await asyncio.wait_for(pending.changed.wait(), timeout=2.0)

    shutdown = asyncio.create_task(coordinator.async_shutdown())
    await asyncio.sleep(0)
    assert not shutdown.done()

    release.set()
    await shutdown
    await asyncio.gather(first_request, second_request)

    assert written == [(ROOM, 21.0)]
    assert emu.writes == []


async def test_room_set_point_writes_one_scaled_word_and_shifts_the_curve(hass, start_emulator):
    emu, entry = await owner_plant(hass, start_emulator)
    coordinator = hass.data[DOMAIN][entry.entry_id]
    curve = c.ATTR_HOLDING_SET_POINT_HEAT_CURVE_Y_1
    before = coordinator.data[curve]
    entity_id = room_climate_id(hass, entry)

    await set_temperature(hass, entity_id, 21.5)

    assert writes(emu) == [(6, 5, (2150,))]
    assert float(hass.states.get(entity_id).attributes["temperature"]) == 21.5
    assert coordinator.data[curve] == pytest.approx(before + 2.0)  # factor 2.0 per K for heating circuit 1


async def test_hot_water_writes_only_changed_registers_in_a_safe_order(hass, start_emulator):
    emu, entry = await owner_plant(hass, start_emulator)
    entity_id = hot_water_climate_id(hass, entry)
    context = await user_context(hass)

    await set_range(hass, entity_id, 42.5, 58.0, context)  # raising: stop first
    assert writes(emu) == [(6, 23, (5800,)), (6, 22, (4250,))]
    await set_range(hass, entity_id, 35.0, 50.0, context)  # lowering: start first
    assert writes(emu)[2:] == [(6, 22, (3500,)), (6, 23, (5000,))]
    await set_range(hass, entity_id, 35.0, 52.0, context)  # only the stop changed
    assert writes(emu)[4:] == [(6, 23, (5200,))]

    state = hass.states.get(entity_id)
    assert (state.attributes["target_temp_low"], state.attributes["target_temp_high"]) == (35.0, 52.0)


async def test_hot_water_range_needs_the_changed_register_enabled(hass, start_emulator):
    options = {CONF_ALLOW_SETTINGS_WRITE: True, setting_option_key(STOP): True}
    emu, entry = await owner_plant(hass, start_emulator, options=options)
    entity_id = hot_water_climate_id(hass, entry)
    assert hass.states.get(entity_id).attributes["controls"] == ["holding_23"]

    with pytest.raises(HomeAssistantError):
        await set_range(hass, entity_id, 42.0, 57.0)  # start is not enabled
    await set_range(hass, entity_id, 40.0, 58.0)
    assert writes(emu) == [(6, 23, (5800,))]


@pytest.mark.parametrize(
    "register, value",
    [
        (ROOM, 30.5),  # above the range
        (ROOM, 9.5),  # below the range
        (ROOM, 21.25),  # not a multiple of 0.5 K
        (START, 24.5),  # below 25 degC
        (START, 53.0),  # less than 5 K below the stop temperature of 57 degC
        (STOP, 44.5),  # less than 5 K above the start temperature of 40 degC
        (STOP, 65.5),  # above 65 degC
    ],
)
async def test_invalid_values_are_rejected_before_sending(hass, start_emulator, register, value):
    emu, entry = await owner_plant(hass, start_emulator)
    with pytest.raises(HomeAssistantError):
        if register == ROOM:
            await set_temperature(hass, room_climate_id(hass, entry), value)
        elif register == START:
            await set_range(hass, hot_water_climate_id(hass, entry), value, 57.0)
        else:
            await set_range(hass, hot_water_climate_id(hass, entry), 40.0, value)
    assert emu.writes == []


async def test_refused_change_resends_the_state_as_read(hass, start_emulator):
    emu, entry = await owner_plant(hass, start_emulator)
    entity_id = hot_water_climate_id(hass, entry)
    before = hass.states.get(entity_id)
    events = state_changes(hass, entity_id)

    with pytest.raises(HomeAssistantError):
        await set_range(hass, entity_id, 53.0, 57.0)  # breaks the 5 K rule

    assert events, "the frontend must get a state_changed event to drop its optimistic value"
    after = hass.states.get(entity_id)
    assert (after.attributes["target_temp_low"], after.attributes["target_temp_high"]) == (40.0, 57.0)
    assert after.last_updated > before.last_updated
    assert emu.writes == []


async def test_unchanged_value_sends_nothing(hass, start_emulator):
    emu, entry = await owner_plant(hass, start_emulator)
    await set_temperature(hass, room_climate_id(hass, entry), 20.5)
    assert emu.writes == []


async def test_write_history_survives_entry_reload(hass, start_emulator):
    emu, entry = await owner_plant(hass, start_emulator)
    client = hass.data[DOMAIN][entry.entry_id].thermia
    history = client.write_history
    await set_temperature(hass, room_climate_id(hass, entry), 21.5)
    writes_remaining = client.writes_remaining
    assert writes(emu) == [(6, 5, (2150,))]

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    reloaded_client = hass.data[DOMAIN][entry.entry_id].thermia
    assert reloaded_client.write_history is history
    assert reloaded_client.writes_remaining == writes_remaining
    assert writes(emu) == [(6, 5, (2150,))]


async def test_value_the_controller_does_not_take_keeps_the_old_state(hass, start_emulator, caplog):
    emu, entry = await owner_plant(hass, start_emulator, apply_writes=False)
    entity_id = room_climate_id(hass, entry)
    with pytest.raises(HomeAssistantError) as raised:
        await set_temperature(hass, entity_id, 22.0)
    assert writes(emu) == [(6, 5, (2200,))]  # sent once, never retried
    assert float(hass.states.get(entity_id).attributes["temperature"]) == 20.5
    texts = [str(raised.value), *(r.getMessage() for r in caplog.records if r.name.startswith("custom_components"))]
    assert not any(emu.host in text for text in texts)


async def test_library_write_limit_is_reported_as_homeassistant_error(
    hass, start_emulator, monkeypatch
):
    emu, entry = await owner_plant(hass, start_emulator)
    coordinator = hass.data[DOMAIN][entry.entry_id]

    async def reject_write(register, value):
        raise GenesisWriteLimitError("write limit reached")

    monkeypatch.setattr(coordinator.thermia, "async_set", reject_write)
    entity_id = room_climate_id(hass, entry)
    events = state_changes(hass, entity_id)
    with pytest.raises(HomeAssistantError) as raised:
        await set_temperature(hass, entity_id, 21.5)

    assert raised.value.translation_key == "setting_write_limit"
    assert events and float(hass.states.get(entity_id).attributes["temperature"]) == 20.5
    assert emu.writes == []


async def test_write_policy_allows_one_write_per_second_and_100_per_day(hass, start_emulator, monkeypatch):
    emu, entry = await owner_plant(hass, start_emulator)
    client = hass.data[DOMAIN][entry.entry_id].thermia
    now = [1000.0]
    monkeypatch.setattr(write_guard, "_monotonic", lambda: now[0])
    entity_id = room_climate_id(hass, entry)
    context = await user_context(hass)

    await set_temperature(hass, entity_id, 21.0, context)
    assert client.writes_remaining == 99
    now[0] += 1.0
    await set_temperature(hass, entity_id, 21.5, context)  # a quick correction is accepted
    assert writes(emu) == [(6, 5, (2100,)), (6, 5, (2150,))]

    with pytest.raises(HomeAssistantError) as raised:
        await set_temperature(hass, entity_id, 22.0, context)  # same second
    assert raised.value.translation_key == "setting_write_limit"
    assert len(emu.writes) == 2


async def test_room_climate_shows_the_chosen_room_sensor(hass, start_emulator):
    hass.states.async_set("sensor.living_room", "21.3", {"unit_of_measurement": "°C"})
    emu, entry = await owner_plant(
        hass, start_emulator, options={**OPT_IN, CONF_ROOM_TEMPERATURE_ENTITY: "sensor.living_room"}
    )
    entity_id = room_climate_id(hass, entry)
    assert hass.states.get(entity_id).attributes["current_temperature"] == 21.3

    hass.states.async_set("sensor.living_room", "71.6", {"unit_of_measurement": "°F"})
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).attributes["current_temperature"] == 22.0

    hass.states.async_set("sensor.living_room", "unavailable", {"unit_of_measurement": "°C"})
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).attributes["current_temperature"] is None
    assert emu.writes == []


async def test_turning_the_option_on_and_off_adds_and_removes_the_entities(hass, start_emulator):
    emu, entry = await owner_plant(hass, start_emulator, options={})
    assert hot_water_climate_id(hass, entry) is None
    assert room_climate_id(hass, entry) is None

    async def submit(**fields):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {**HC2_RETURN_DEFAULTS, **fields}
        )
        if result.get("step_id") == "write_access":
            result = await hass.config_entries.options.async_configure(
                result["flow_id"],
                {setting_option_key(register): True for register in (ROOM, START, STOP)},
            )
        assert result["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()

    await submit(**{CONF_ALLOW_SETTINGS_WRITE: True})
    assert hot_water_climate_id(hass, entry) is not None
    assert room_climate_id(hass, entry) is not None
    assert hass.data[DOMAIN][entry.entry_id].thermia.read_only is False

    await submit(**{CONF_ALLOW_SETTINGS_WRITE: False})
    assert hot_water_climate_id(hass, entry) is None
    assert room_climate_id(hass, entry) is None
    assert not any(key.startswith("write_") for key in entry.options)
    assert CONF_ROOM_TEMPERATURE_ENTITY not in entry.options
    assert hass.states.async_entity_ids("number") == []
    assert hass.states.async_entity_ids("climate") == []
    assert hass.data[DOMAIN][entry.entry_id].thermia.read_only is True
    assert emu.writes == []
