"""Diagnostics download: topology and read status, never host, serial number or readings."""

from __future__ import annotations

import json
from types import SimpleNamespace

from custom_components.genesis_wp.const import CONF_ALLOW_SETTINGS_WRITE
from custom_components.genesis_wp.const import CONF_ROOM_TEMPERATURE_ENTITY
from custom_components.genesis_wp.const import DOMAIN
from custom_components.genesis_wp.diagnostics import _register_status
from custom_components.genesis_wp.diagnostics import async_get_config_entry_diagnostics
from custom_components.genesis_wp.settings_write import setting_option_key
from genesis_wp import const as c
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import get_diagnostics_for_config_entry

from .harness import OWNER_PLANT_615
from .harness import PROFILE_615
from .helpers import entry_data
from .test_options import setup_with_options

REDACTED = "**REDACTED**"
SETTINGS = (
    c.ATTR_HOLDING_COMFORT_WHEEL_SETTING,
    c.ATTR_HOLDING_START_TEMPERATURE_TAP_WATER,
    c.ATTR_HOLDING_STOP_TEMPERATURE_TAP_WATER,
)


async def test_download_names_absent_modules_and_hides_the_host(hass, hass_client, start_emulator):
    emu = await start_emulator(PROFILE_615, capabilities=OWNER_PLANT_615)
    entry = await setup_with_options(
        hass, emu, {CONF_ROOM_TEMPERATURE_ENTITY: "sensor.living_room"}
    )
    assert await async_setup_component(hass, "diagnostics", {})

    dump = await get_diagnostics_for_config_entry(hass, hass_client, entry)

    assert dump["entry"]["data"]["host"] == REDACTED
    assert dump["entry"]["options"][CONF_ROOM_TEMPERATURE_ENTITY] == REDACTED
    assert emu.host not in json.dumps(dump)
    assert dump["loaded"] is True
    assert dump["last_update_success"] is True
    # Not-fitted modules are reported as absent, never as a zero reading.
    assert dump["capabilities"]["buffer_tank"]["state"] == "absent"
    assert dump["capabilities"]["heating_circuit_2"]["state"] == "absent"
    assert dump["capabilities"]["hot_water"]["state"] == "present"
    assert dump["capabilities"]["hot_water"]["evidence"]
    assert dump["capabilities_at_setup"]["buffer_tank"] == "absent"
    assert dump["excluded_register_count"] > 0
    # Only a status per register: no reading can leak.
    assert set(dump["registers"].values()) <= {"value", "none", "unread", "not_read"}
    assert "value" in dump["registers"].values()


async def test_download_reports_read_only_and_never_writes(hass, start_emulator):
    emu = await start_emulator(PROFILE_615, capabilities=OWNER_PLANT_615)
    entry = await setup_with_options(hass, emu, {})

    write = (await async_get_config_entry_diagnostics(hass, entry))["write"]

    assert write == {"read_only": True, "writable_registers": None, "writes_remaining": None}
    assert emu.writes == []


async def test_download_lists_the_opted_in_registers(hass, start_emulator):
    emu = await start_emulator(PROFILE_615, capabilities=OWNER_PLANT_615)
    options = {CONF_ALLOW_SETTINGS_WRITE: True, **{setting_option_key(r): True for r in SETTINGS}}
    entry = await setup_with_options(hass, emu, options)

    write = (await async_get_config_entry_diagnostics(hass, entry))["write"]

    assert write["read_only"] is False
    assert write["writable_registers"] == sorted(SETTINGS)
    assert write["writes_remaining"] > 0
    assert emu.writes == []


async def test_download_of_an_entry_that_is_not_loaded_still_hides_the_host(hass):
    entry = MockConfigEntry(domain=DOMAIN, data=entry_data(SimpleNamespace(
        host="heatpump.example", port=502, profile=SimpleNamespace(model="stiebel_wpe_i_07_1")
    )))
    entry.add_to_hass(hass)

    dump = await async_get_config_entry_diagnostics(hass, entry)

    assert dump["loaded"] is False
    assert dump["entry"]["data"]["host"] == REDACTED
    assert "heatpump.example" not in json.dumps(dump)


def test_register_status_never_exposes_a_value():
    coordinator = SimpleNamespace(
        thermia=SimpleNamespace(unread={"unread_register"}),
        data={"fitted": 21.5, "unread_register": 5, "not_fitted": None},
    )
    assert _register_status(coordinator, "fitted") == "value"
    assert _register_status(coordinator, "not_fitted") == "none"
    assert _register_status(coordinator, "unread_register") == "unread"
    assert _register_status(coordinator, "never_polled") == "not_read"
    coordinator.data = None
    assert _register_status(coordinator, "fitted") == "not_read"
