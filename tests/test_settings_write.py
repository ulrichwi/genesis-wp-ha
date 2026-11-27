"""Opt-in writes of three controller settings, only ever against the loopback emulator."""

from __future__ import annotations

import pytest

from custom_components.genesis_wp.const import CONF_ALLOW_SETTINGS_WRITE
from custom_components.genesis_wp.const import DOMAIN
from custom_components.genesis_wp.const import HC2_RETURN_DEFAULTS
from genesis_wp import const as c
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from .harness import OWNER_PLANT_615
from .harness import PROFILE_615
from .test_options import setup_with_options

ROOM = c.ATTR_HOLDING_COMFORT_WHEEL_SETTING
START = c.ATTR_HOLDING_START_TEMPERATURE_TAP_WATER
STOP = c.ATTR_HOLDING_STOP_TEMPERATURE_TAP_WATER
OPT_IN = {CONF_ALLOW_SETTINGS_WRITE: True}


def number_ids(hass, entry) -> dict[str, str]:
    """Entity ID of each number entity of the entry, by the register it changes."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    registry = er.async_get(hass)
    ids = {}
    for register in (ROOM, START, STOP):
        entity_id = registry.async_get_entity_id("number", DOMAIN, f"{coordinator.unique_id(register)}_number")
        if entity_id is not None:
            ids[register] = entity_id
    return ids


async def set_value(hass, entity_id, value):
    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id, "value": value}, blocking=True
    )


async def owner_plant(hass, start_emulator, options=OPT_IN, **emulator_options):
    emu = await start_emulator(PROFILE_615, capabilities=OWNER_PLANT_615, **emulator_options)
    entry = await setup_with_options(hass, emu, options)
    return emu, entry


def writes(emu):
    return [(r.function_code, r.address, r.values) for r in emu.writes]


async def test_opt_in_off_creates_no_number_and_stays_read_only(hass, start_emulator):
    emu, entry = await owner_plant(hass, start_emulator, options={})
    assert number_ids(hass, entry) == {}
    assert hass.data[DOMAIN][entry.entry_id].thermia.read_only is True
    assert emu.writes == []


async def test_opt_in_creates_exactly_the_three_numbers(hass, start_emulator):
    emu, entry = await owner_plant(hass, start_emulator)
    assert hass.data[DOMAIN][entry.entry_id].thermia.read_only is False
    ids = number_ids(hass, entry)
    assert set(ids) == {ROOM, START, STOP}
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert {e.domain for e in entities} == {"binary_sensor", "sensor", "number"}
    assert len([e for e in entities if e.domain == "number"]) == 3

    room = hass.states.get(ids[ROOM])
    assert float(room.state) == 20.5
    assert (room.attributes["min"], room.attributes["max"], room.attributes["step"]) == (10.0, 30.0, 0.5)
    start, stop = hass.states.get(ids[START]), hass.states.get(ids[STOP])
    assert float(start.state) == 40.0 and float(stop.state) == 57.0
    assert (start.attributes["min"], start.attributes["max"]) == (25.0, 52.0)  # stop - 5 K
    assert (stop.attributes["min"], stop.attributes["max"]) == (45.0, 65.0)  # start + 5 K
    assert emu.writes == []


async def test_hot_water_numbers_need_the_module(hass, start_emulator):
    entry = await setup_with_options(hass, await start_emulator(PROFILE_615), OPT_IN)  # hot water absent
    assert set(number_ids(hass, entry)) == {ROOM}


async def test_room_set_point_writes_one_scaled_word_and_shifts_the_curve(hass, start_emulator):
    emu, entry = await owner_plant(hass, start_emulator)
    coordinator = hass.data[DOMAIN][entry.entry_id]
    curve = c.ATTR_HOLDING_SET_POINT_HEAT_CURVE_Y_1
    before = coordinator.data[curve]

    await set_value(hass, number_ids(hass, entry)[ROOM], 21.5)

    assert writes(emu) == [(6, 5, (2150,))]
    assert float(hass.states.get(number_ids(hass, entry)[ROOM]).state) == 21.5
    assert coordinator.data[curve] == pytest.approx(before + 2.0)  # factor 2.0 per K for heating circuit 1


async def test_hot_water_writes_go_to_their_registers(hass, start_emulator):
    emu, entry = await owner_plant(hass, start_emulator)
    ids = number_ids(hass, entry)
    await set_value(hass, ids[STOP], 58.0)
    await set_value(hass, ids[START], 42.5)
    assert writes(emu) == [(6, 23, (5800,)), (6, 22, (4250,))]
    assert float(hass.states.get(ids[START]).state) == 42.5
    assert float(hass.states.get(ids[STOP]).state) == 58.0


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
        await set_value(hass, number_ids(hass, entry)[register], value)
    assert emu.writes == []


async def test_unchanged_value_sends_nothing(hass, start_emulator):
    emu, entry = await owner_plant(hass, start_emulator)
    await set_value(hass, number_ids(hass, entry)[ROOM], 20.5)
    assert emu.writes == []


async def test_value_the_controller_does_not_take_keeps_the_old_state(hass, start_emulator, caplog):
    emu, entry = await owner_plant(hass, start_emulator, apply_writes=False)
    entity_id = number_ids(hass, entry)[ROOM]
    with pytest.raises(HomeAssistantError) as raised:
        await set_value(hass, entity_id, 22.0)
    assert writes(emu) == [(6, 5, (2200,))]  # sent once, never retried
    assert float(hass.states.get(entity_id).state) == 20.5
    texts = [str(raised.value), *(r.getMessage() for r in caplog.records if r.name.startswith("custom_components"))]
    assert not any(emu.host in text for text in texts)


async def test_turning_the_option_on_and_off_adds_and_removes_the_entities(hass, start_emulator):
    emu, entry = await owner_plant(hass, start_emulator, options={})
    assert number_ids(hass, entry) == {}

    async def submit(**fields):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {**HC2_RETURN_DEFAULTS, **fields}
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()

    await submit(**OPT_IN)
    assert set(number_ids(hass, entry)) == {ROOM, START, STOP}
    assert hass.data[DOMAIN][entry.entry_id].thermia.read_only is False

    await submit(**{CONF_ALLOW_SETTINGS_WRITE: False})
    assert number_ids(hass, entry) == {}
    assert hass.states.async_entity_ids("number") == []
    assert hass.data[DOMAIN][entry.entry_id].thermia.read_only is True
    assert emu.writes == []
