"""Diagnostics download of a config entry: topology evidence, no host, serial number or readings."""
from __future__ import annotations

from typing import Any

import genesis_wp
from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .const import CONF_ROOM_TEMPERATURE_ENTITY
from .const import DOMAIN

# The host is topology; the room entity ID names a room of the household.
TO_REDACT = {CONF_HOST, CONF_ROOM_TEMPERATURE_ENTITY}


def _register_status(coordinator, name: str) -> str:
    """How the last update left a register, without its value."""
    if name in coordinator.thermia.unread:
        return "unread"
    if coordinator.data is None or name not in coordinator.data:
        return "not_read"
    # The library returns None for a not-fitted or unavailable register.
    return "value" if coordinator.data[name] is not None else "none"


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    """Describe the entry and what the last update could and could not read."""
    diagnostics: dict[str, Any] = {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "library_version": genesis_wp.__version__,
    }
    coordinator = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if coordinator is None:
        diagnostics["loaded"] = False
        return diagnostics

    client = coordinator.thermia
    writable = client.writable_registers
    diagnostics.update(
        {
            "loaded": True,
            "model": coordinator.kind,
            "emulated": coordinator.emulator is not None,
            "last_update_success": coordinator.last_update_success,
            "update_interval_s": coordinator.update_interval.total_seconds(),
            "platforms": list(coordinator.platforms),
            "write": {
                "read_only": client.read_only,
                "writable_registers": None if writable is None else sorted(writable),
                "writes_remaining": client.writes_remaining,
            },
            "capabilities": {
                name: {
                    "state": cap.state,
                    "enabled": cap.enabled,
                    "overridden": cap.overridden,
                    "rule": cap.rule,
                    "evidence": list(cap.evidence),
                }
                for name, cap in sorted(client.capabilities.items())
            },
            "capabilities_at_setup": dict(sorted((coordinator.setup_capabilities or {}).items())),
            "capabilities_seen": sorted(client.capabilities_seen),
            "excluded_register_count": len(coordinator.excluded),
            "registers": {name: _register_status(coordinator, name) for name in sorted(coordinator.attributes)},
        }
    )
    return diagnostics
