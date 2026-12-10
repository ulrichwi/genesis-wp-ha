"""The opt-in writable settings as Home Assistant climate entities.

The room set point is a single-target climate; the hot water start and stop temperatures are
one climate with a target range (low = start, high = stop). Both run in a fixed heating mode.
"""

import logging
import math
from contextvars import ContextVar

from genesis_wp.const import ATTR_INPUT_ROOM_TEMPERATURE_SENSOR
from genesis_wp.const import ATTR_INPUT_TAP_WATER_WEIGHTED_TEMPERATURE
from genesis_wp.const import KEY_ADDRESS
from genesis_wp.const import KEY_REG_TYPE
from genesis_wp.const import REGISTERS
from homeassistant.components.climate import ATTR_TARGET_TEMP_HIGH
from homeassistant.components.climate import ATTR_TARGET_TEMP_LOW
from homeassistant.components.climate import ATTR_TEMPERATURE
from homeassistant.components.climate import ClimateEntity
from homeassistant.components.climate import ClimateEntityFeature
from homeassistant.components.climate import HVACMode
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.const import UnitOfTemperature
from homeassistant.core import Context
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util.unit_conversion import TemperatureConverter

from .const import CONF_ROOM_TEMPERATURE_ENTITY
from .const import DOMAIN
from .settings_write import HOT_WATER_START
from .settings_write import HOT_WATER_START_MIN
from .settings_write import HOT_WATER_STOP
from .settings_write import HOT_WATER_STOP_MAX
from .settings_write import ROOM_SET_POINT
from .settings_write import STEP
from .settings_write import SettingRejected
from .settings_write import validate

_LOGGER = logging.getLogger(__name__)
_NATIVE_TEMPERATURE_API = hasattr(ClimateEntity, "native_temperature_unit")


def _register_id(register) -> str:
    """The frontend anchor of a register, as exposed by register entities."""
    spec = REGISTERS[register]
    return f"{spec[KEY_REG_TYPE]}_{spec[KEY_ADDRESS]}"


def _readable(coordinator, register) -> bool:
    """True when the model has the register and its module is not excluded."""
    return bool(REGISTERS[register][coordinator.kind]) and register not in coordinator.excluded


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Add the settings explicitly enabled for this heat pump."""
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    writable_registers = coordinator.thermia.writable_registers or frozenset()
    climates = []
    if not coordinator.thermia.read_only:
        if ROOM_SET_POINT in writable_registers and _readable(coordinator, ROOM_SET_POINT):
            climates.append(
                RoomSetPointClimate(coordinator, config_entry.options.get(CONF_ROOM_TEMPERATURE_ENTITY))
            )
        hot_water = [r for r in (HOT_WATER_START, HOT_WATER_STOP) if r in writable_registers]
        if hot_water and all(_readable(coordinator, r) for r in (HOT_WATER_START, HOT_WATER_STOP)):
            climates.append(HotWaterClimate(coordinator, frozenset(hot_water)))
    async_add_entities(climates, False)
    coordinator.setup_entity_ids["climate"] = {climate.unique_id for climate in climates}


class SettingClimate(ClimateEntity):
    """Shared write handling: signed-in callers only, and a refused change re-sends the read state."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_hvac_mode = HVACMode.HEAT
    _attr_hvac_modes = [HVACMode.HEAT]
    _attr_target_temperature_step = STEP
    if _NATIVE_TEMPERATURE_API:
        _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    else:
        _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _unrecorded_attributes = frozenset({"controls"})

    def __init__(self, coordinator, controls):
        """Initialize; ``controls`` are the writable registers this entity changes."""
        self.coordinator = coordinator
        self._controls = tuple(controls)
        self._service_context: ContextVar[Context | None] = ContextVar(
            "setting_write_service_context", default=None
        )

    @property
    def capability_attributes(self):
        """Name the registers this entity changes, so the panel can link their rows to it."""
        return {
            **(super().capability_attributes or {}),
            "controls": [_register_id(register) for register in self._controls],
        }

    @callback
    def async_set_context(self, context: Context) -> None:
        """Capture the caller context supplied by Home Assistant's entity service handler."""
        super().async_set_context(context)
        self._service_context.set(context)

    async def async_added_to_hass(self):
        """Follow coordinator updates."""
        await super().async_added_to_hass()
        self.async_on_remove(self.coordinator.async_add_listener(self.async_write_ha_state))

    async def _async_write(self, writes) -> None:
        """Send ``(register, value)`` pairs in order; on any refusal re-send the state as read."""
        context = self._service_context.get()
        self._service_context.set(None)
        try:
            if context is None or context.user_id is None:
                _LOGGER.warning(
                    "Refusing setting %s write without an authenticated user context",
                    ", ".join(register for register, _ in writes),
                )
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="setting_write_user_required",
                )
            for register, value in writes:
                await self.coordinator.async_request_write_setting(register, value)
        except HomeAssistantError:
            self._async_resync()
            raise

    @callback
    def _async_resync(self) -> None:
        """Force a state_changed event so the frontend drops the value it optimistically shows."""
        self._attr_force_update = True
        try:
            self.async_write_ha_state()
        finally:
            self._attr_force_update = False

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """The entity is always in heat mode; changing to its only mode is a no-op."""


class RoomSetPointClimate(SettingClimate):
    """The heating-circuit-one room target; the current temperature comes from a chosen sensor or T34."""

    _attr_max_temp = 30.0
    _attr_min_temp = 10.0
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE
    _attr_translation_key = "room_set_point"

    def __init__(self, coordinator, room_sensor: str | None):
        """Initialize on the same category device as the read-only register sensor."""
        super().__init__(coordinator, (ROOM_SET_POINT,))
        self._room_sensor = room_sensor or None
        self._attr_unique_id = f"{coordinator.unique_id(ROOM_SET_POINT)}_climate"
        self._attr_device_info = coordinator.device_info_for(ROOM_SET_POINT)

    @property
    def available(self):
        """Unavailable when the update failed, or the register is not fitted or was not read."""
        return (
            self.coordinator.last_update_success
            and self.coordinator.has_value(ROOM_SET_POINT)
        )

    def _target_temperature_value(self):
        """The room set point as last read."""
        return self.coordinator.data.get(ROOM_SET_POINT) if self.available else None

    def _current_temperature_value(self):
        """The chosen sensor in °C, else the controller's room sensor T34 if fitted, else None."""
        if self._room_sensor is not None:
            return self._sensor_temperature()
        if self.coordinator.has_value(ATTR_INPUT_ROOM_TEMPERATURE_SENSOR):
            return self.coordinator.data[ATTR_INPUT_ROOM_TEMPERATURE_SENSOR]
        return None

    if _NATIVE_TEMPERATURE_API:

        @property
        def native_target_temperature(self):
            return self._target_temperature_value()

        @property
        def native_current_temperature(self):
            return self._current_temperature_value()

    else:

        @property
        def target_temperature(self):
            return self._target_temperature_value()

        @property
        def current_temperature(self):
            return self._current_temperature_value()

    def _sensor_temperature(self):
        """The chosen sensor's state converted to °C; None when missing, not numeric or not a temperature."""
        state = self.hass.states.get(self._room_sensor)
        if state is None:
            return None
        try:
            value = float(state.state)
        except ValueError:
            return None
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
        if not math.isfinite(value) or unit not in TemperatureConverter.VALID_UNITS:
            return None
        return round(TemperatureConverter.convert(value, unit, UnitOfTemperature.CELSIUS), 2)

    async def async_added_to_hass(self):
        """Subscribe the registers, and the chosen room sensor if any."""
        await super().async_added_to_hass()
        if self._room_sensor is not None:
            self.coordinator.registerAttribute([ROOM_SET_POINT])
            self.async_on_remove(
                async_track_state_change_event(self.hass, [self._room_sensor], self._async_room_sensor_changed)
            )
        elif _readable(self.coordinator, ATTR_INPUT_ROOM_TEMPERATURE_SENSOR):
            self.coordinator.registerAttribute([ROOM_SET_POINT, ATTR_INPUT_ROOM_TEMPERATURE_SENSOR])
        else:
            self.coordinator.registerAttribute([ROOM_SET_POINT])

    @callback
    def _async_room_sensor_changed(self, _event) -> None:
        """Show the chosen sensor's new value."""
        self.async_write_ha_state()

    async def async_set_temperature(self, **kwargs):
        """Change the target through the coordinator's validated write path."""
        await self._async_write([(ROOM_SET_POINT, kwargs.get(ATTR_TEMPERATURE))])


class HotWaterClimate(SettingClimate):
    """Hot water charging as a target range: low is the start, high the stop temperature."""

    _attr_max_temp = HOT_WATER_STOP_MAX
    _attr_min_temp = HOT_WATER_START_MIN
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE_RANGE
    _attr_translation_key = "hot_water"

    def __init__(self, coordinator, writable: frozenset[str]):
        """Initialize on the hot water category device; ``writable`` holds the enabled registers."""
        super().__init__(coordinator, [r for r in (HOT_WATER_START, HOT_WATER_STOP) if r in writable])
        self._writable = writable
        self._attr_unique_id = f"{coordinator.unique_id(HOT_WATER_START)}_climate"
        self._attr_device_info = coordinator.device_info_for(HOT_WATER_START)

    @property
    def available(self):
        """Unavailable when the update failed, or either temperature is not fitted or was not read."""
        return (
            self.coordinator.last_update_success
            and self.coordinator.has_value(HOT_WATER_START)
            and self.coordinator.has_value(HOT_WATER_STOP)
        )

    def _target_temperature_low_value(self):
        """The start temperature as last read."""
        return self.coordinator.data.get(HOT_WATER_START) if self.available else None

    def _target_temperature_high_value(self):
        """The stop temperature as last read."""
        return self.coordinator.data.get(HOT_WATER_STOP) if self.available else None

    def _current_temperature_value(self):
        """The weighted hot water temperature, or None when not fitted."""
        if self.coordinator.has_value(ATTR_INPUT_TAP_WATER_WEIGHTED_TEMPERATURE):
            return self.coordinator.data[ATTR_INPUT_TAP_WATER_WEIGHTED_TEMPERATURE]
        return None

    if _NATIVE_TEMPERATURE_API:

        @property
        def native_target_temperature_low(self):
            return self._target_temperature_low_value()

        @property
        def native_target_temperature_high(self):
            return self._target_temperature_high_value()

        @property
        def native_current_temperature(self):
            return self._current_temperature_value()

    else:

        @property
        def target_temperature_low(self):
            return self._target_temperature_low_value()

        @property
        def target_temperature_high(self):
            return self._target_temperature_high_value()

        @property
        def current_temperature(self):
            return self._current_temperature_value()

    async def async_added_to_hass(self):
        """Subscribe both temperatures and the weighted hot water temperature."""
        await super().async_added_to_hass()
        registers = [HOT_WATER_START, HOT_WATER_STOP]
        if _readable(self.coordinator, ATTR_INPUT_TAP_WATER_WEIGHTED_TEMPERATURE):
            registers.append(ATTR_INPUT_TAP_WATER_WEIGHTED_TEMPERATURE)
        self.coordinator.registerAttribute(registers)

    async def async_set_temperature(self, **kwargs):
        """Write only the changed temperatures, in an order that keeps the 5 K gap at every step."""
        low = kwargs.get(ATTR_TARGET_TEMP_LOW)
        high = kwargs.get(ATTR_TARGET_TEMP_HIGH)
        try:
            if low is None or high is None:
                raise SettingRejected("setting_not_a_number")
            changes = [
                (register, value)
                for register, value, current in (
                    (HOT_WATER_START, low, self._target_temperature_low_value()),
                    (HOT_WATER_STOP, high, self._target_temperature_high_value()),
                )
                if value != current
            ]
            for register, _ in changes:
                if register not in self._writable:
                    raise SettingRejected("setting_not_writable", register=register)
            # Check the final pair before anything is sent, so a refusal never leaves half a change.
            validate(HOT_WATER_START, low, high)
            validate(HOT_WATER_STOP, high, low)
        except SettingRejected as rejected:
            self._async_resync()
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key=rejected.key,
                translation_placeholders=rejected.placeholders,
            ) from None
        # Raising: the stop moves first; lowering: the start moves first.
        current_high = self._target_temperature_high_value()
        if current_high is not None and high > current_high:
            changes.sort(key=lambda change: change[0] != HOT_WATER_STOP)
        await self._async_write(changes)
