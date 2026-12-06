"""The only settings the integration may change on the heat pump, and their limits.

The whitelist is fixed: the climate and number platforms and the coordinator's write method
refuse anything else. The limits are those of the manufacturer's app; neither the register lists
nor the library carry them.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

from genesis_wp import RECOMMENDED_WRITABLE_REGISTERS
from genesis_wp import const as genesis_const

ROOM_SET_POINT = genesis_const.ATTR_HOLDING_COMFORT_WHEEL_SETTING
HOT_WATER_START = genesis_const.ATTR_HOLDING_START_TEMPERATURE_TAP_WATER
HOT_WATER_STOP = genesis_const.ATTR_HOLDING_STOP_TEMPERATURE_TAP_WATER

STEP = 0.5  # [K]
HOT_WATER_GAP = 5.0  # [K] the stop temperature stays at least this far above the start temperature
HOT_WATER_START_MIN = 25.0  # [degC]
HOT_WATER_STOP_MIN = 30.0  # [degC]
HOT_WATER_STOP_MAX = 65.0  # [degC]
WRITE_DEBOUNCE_SECONDS = 0.5  # [s]
# The guard bounds wear of the controller's non-volatile memory, not how fast a user corrects a value.
WRITE_MIN_INTERVAL_SECONDS = 1.0  # [s] between two writes of the same setting
WRITE_MAX_PER_DAY = 100  # writes in any rolling 24 hours


@dataclass(frozen=True)
class WritableSetting:
    """One whitelisted holding register; ``partner`` is the register its limits depend on."""

    key: str  # translation key of the entity and the error messages
    partner: str | None = None


WRITABLE_SETTINGS = {
    ROOM_SET_POINT: WritableSetting("room_set_point"),
    HOT_WATER_START: WritableSetting("hot_water_start_temperature", partner=HOT_WATER_STOP),
    HOT_WATER_STOP: WritableSetting("hot_water_stop_temperature", partner=HOT_WATER_START),
}
SETTING_OPTION_KEYS = frozenset(f"write_{setting.key}" for setting in WRITABLE_SETTINGS.values())


def setting_option_key(register: str) -> str:
    """Option key for enabling one writable setting."""
    return f"write_{WRITABLE_SETTINGS[register].key}"


def settings_for_model(model: str) -> tuple[str, ...]:
    """The integration settings recommended for ``model`` by the library."""
    recommended = RECOMMENDED_WRITABLE_REGISTERS.get(model, frozenset())
    return tuple(register for register in WRITABLE_SETTINGS if register in recommended)


def selected_settings(model: str, options: Mapping[str, object]) -> frozenset[str]:
    """Settings explicitly enabled in the options flow and recommended for ``model``."""
    return frozenset(
        register
        for register in settings_for_model(model)
        if options.get(setting_option_key(register)) is True
    )


def bounds(register: str, partner_value: float | None) -> tuple[float, float]:
    """Lowest and highest value of ``register`` given the current value of its partner, if known."""
    if register == ROOM_SET_POINT:
        return 10.0, 30.0
    if register == HOT_WATER_START:
        highest = HOT_WATER_STOP_MAX if partner_value is None else partner_value
        return HOT_WATER_START_MIN, highest - HOT_WATER_GAP
    if register == HOT_WATER_STOP:
        lowest = HOT_WATER_STOP_MIN if partner_value is None else max(HOT_WATER_STOP_MIN, partner_value + HOT_WATER_GAP)
        return lowest, HOT_WATER_STOP_MAX
    raise KeyError(register)


class SettingRejected(ValueError):
    """A value the integration refuses before anything is sent; carries its message key and placeholders."""

    def __init__(self, key: str, **placeholders: str):
        super().__init__(key)
        self.key = key
        self.placeholders = placeholders


def validate(register: str, value, partner_value: float | None) -> float:
    """The value as a float, or ``SettingRejected`` when ``register`` or ``value`` is not allowed."""
    if register not in WRITABLE_SETTINGS:
        raise SettingRejected("setting_not_writable", register=register)
    setting = WRITABLE_SETTINGS[register]
    if setting.partner is not None and partner_value is None:
        raise SettingRejected("setting_partner_unknown")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise SettingRejected("setting_not_a_number")
    if (value / STEP) % 1:
        raise SettingRejected("setting_step", step=str(STEP))
    lowest, highest = bounds(register, partner_value)
    if not lowest <= value <= highest:
        raise SettingRejected("setting_out_of_range", minimum=str(lowest), maximum=str(highest))
    return float(value)
