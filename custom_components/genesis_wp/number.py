"""The opt-in write platform: three controller settings as number entities."""
import logging
from contextvars import ContextVar

from genesis_wp.const import REGISTERS
from homeassistant.components.number import NumberDeviceClass
from homeassistant.components.number import NumberEntity
from homeassistant.components.number import NumberMode
from homeassistant.core import Context
from homeassistant.core import callback
from homeassistant.const import EntityCategory
from homeassistant.const import UnitOfTemperature
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from .settings_write import ROOM_SET_POINT
from .settings_write import STEP
from .settings_write import WRITABLE_SETTINGS
from .settings_write import bounds

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Add only settings explicitly enabled for this heat pump."""
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    numbers = []
    if not coordinator.thermia.read_only:
        writable_registers = coordinator.thermia.writable_registers or frozenset()
        numbers = [
            SettingNumber(coordinator, register)
            for register in WRITABLE_SETTINGS
            if register in writable_registers
            and register != ROOM_SET_POINT
            and REGISTERS[register][coordinator.kind]
            and register not in coordinator.excluded
        ]
    async_add_entities(numbers, False)
    coordinator.setup_entity_ids["number"] = {number.unique_id for number in numbers}


class SettingNumber(NumberEntity):
    """One whitelisted holding register that Home Assistant may change; its limits follow its partner."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_step = STEP
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, register):
        """Initialize; the number sits on the register's category device, like the setting's sensor."""
        self.coordinator = coordinator
        self.register = register
        self._partner = WRITABLE_SETTINGS[register].partner
        self._attr_translation_key = WRITABLE_SETTINGS[register].key
        self._attr_unique_id = f"{coordinator.unique_id(register)}_number"
        self._attr_device_info = coordinator.device_info_for(register)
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
        """Unavailable when the update failed, or this register is not fitted or was not read."""
        return self.coordinator.last_update_success and self.coordinator.has_value(self.register)

    @property
    def native_value(self):
        """The setting as last read."""
        return self.coordinator.data.get(self.register) if self.available else None

    @property
    def native_min_value(self):
        """The lowest value now allowed, given the partner's current value."""
        return bounds(self.register, self.coordinator.setting_partner_value(self.register))[0]

    @property
    def native_max_value(self):
        """The highest value now allowed, given the partner's current value."""
        return bounds(self.register, self.coordinator.setting_partner_value(self.register))[1]

    async def async_added_to_hass(self):
        """Subscribe the registers and follow coordinator updates."""
        await super().async_added_to_hass()
        self.coordinator.registerAttribute([self.register, *([self._partner] if self._partner else [])])
        self.async_on_remove(self.coordinator.async_add_listener(self.async_write_ha_state))

    async def async_set_native_value(self, value):
        """Change the setting through the coordinator's single, validated write path."""
        context = self._service_context.get()
        self._service_context.set(None)
        if context is None or context.user_id is None:
            _LOGGER.warning("Refusing setting %s write without an authenticated user context", self.register)
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="setting_write_user_required",
            )
        await self.coordinator.async_request_write_setting(self.register, value)
