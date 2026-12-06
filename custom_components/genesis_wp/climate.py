"""The opt-in room set point as a Home Assistant climate entity."""

import logging
from contextvars import ContextVar

from genesis_wp.const import REGISTERS
from homeassistant.components.climate import ATTR_TEMPERATURE
from homeassistant.components.climate import ClimateEntity
from homeassistant.components.climate import ClimateEntityFeature
from homeassistant.components.climate import HVACMode
from homeassistant.const import EntityCategory
from homeassistant.const import UnitOfTemperature
from homeassistant.core import Context
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from .settings_write import ROOM_SET_POINT
from .settings_write import STEP

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Add the room set point only when explicitly enabled for this heat pump."""
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    writable_registers = coordinator.thermia.writable_registers or frozenset()
    climates = []
    if (
        not coordinator.thermia.read_only
        and ROOM_SET_POINT in writable_registers
        and REGISTERS[ROOM_SET_POINT][coordinator.kind]
        and ROOM_SET_POINT not in coordinator.excluded
    ):
        climates.append(RoomSetPointClimate(coordinator))
    async_add_entities(climates, False)
    coordinator.setup_entity_ids["climate"] = {climate.unique_id for climate in climates}


class RoomSetPointClimate(ClimateEntity):
    """The heating-circuit-one room target with a fixed heat mode."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG
    _attr_hvac_mode = HVACMode.HEAT
    _attr_hvac_modes = [HVACMode.HEAT]
    _attr_max_temp = 30.0
    _attr_min_temp = 10.0
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE
    _attr_target_temperature_step = STEP
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_translation_key = "room_set_point"

    def __init__(self, coordinator):
        """Initialize on the same category device as the read-only register sensor."""
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.unique_id(ROOM_SET_POINT)}_climate"
        self._attr_device_info = coordinator.device_info_for(ROOM_SET_POINT)
        self._service_context: ContextVar[Context | None] = ContextVar(
            "setting_write_service_context", default=None
        )

    @callback
    def async_set_context(self, context: Context) -> None:
        """Capture the caller context supplied by Home Assistant's entity service handler."""
        super().async_set_context(context)
        self._service_context.set(context)

    @property
    def available(self):
        """Unavailable when the update failed, or the register is not fitted or was not read."""
        return (
            self.coordinator.last_update_success
            and self.coordinator.has_value(ROOM_SET_POINT)
        )

    @property
    def target_temperature(self):
        """The room set point as last read."""
        return self.coordinator.data.get(ROOM_SET_POINT) if self.available else None

    async def async_added_to_hass(self):
        """Subscribe to register updates."""
        await super().async_added_to_hass()
        self.coordinator.registerAttribute([ROOM_SET_POINT])
        self.async_on_remove(self.coordinator.async_add_listener(self.async_write_ha_state))

    async def async_set_temperature(self, **kwargs):
        """Change the target through the coordinator's validated write path."""
        context = self._service_context.get()
        self._service_context.set(None)
        if context is None or context.user_id is None:
            _LOGGER.warning(
                "Refusing setting %s write without an authenticated user context", ROOM_SET_POINT
            )
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="setting_write_user_required",
            )
        await self.coordinator.async_request_write_setting(
            ROOM_SET_POINT, kwargs.get(ATTR_TEMPERATURE)
        )

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """The entity is always in heat mode; changing to its only mode is a no-op."""
