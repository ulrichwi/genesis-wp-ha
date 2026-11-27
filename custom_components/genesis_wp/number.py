"""The opt-in write platform: three controller settings as number entities."""
from genesis_wp.const import REGISTERS
from homeassistant.components.number import NumberDeviceClass
from homeassistant.components.number import NumberEntity
from homeassistant.components.number import NumberMode
from homeassistant.const import EntityCategory
from homeassistant.const import UnitOfTemperature

from .const import DOMAIN
from .settings_write import STEP
from .settings_write import WRITABLE_SETTINGS
from .settings_write import bounds


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Add the whitelisted settings the heat pump has; only reached with the opt-in on."""
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    numbers = []
    if not coordinator.thermia.read_only:
        numbers = [
            SettingNumber(coordinator, register)
            for register in WRITABLE_SETTINGS
            if REGISTERS[register][coordinator.kind] and register not in coordinator.excluded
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
        await self.coordinator.async_write_setting(self.register, value)
