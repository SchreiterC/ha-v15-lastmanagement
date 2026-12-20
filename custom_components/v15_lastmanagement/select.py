"""Single, user-facing operating mode for V15 central load shedding.

Legacy switch entities remain available to existing dashboards and automations.
"""
from homeassistant.components.select import SelectEntity

from .const import DOMAIN
from .device import v15_device_info
from .operating_modes import OPERATING_MODES


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([V15OperatingMode(hass.data[DOMAIN][entry.entry_id])])


class V15OperatingMode(SelectEntity):
    """Mutually exclusive Off / Active / Trial / Demo control."""

    _attr_has_entity_name = False
    _attr_name = "V15 Betriebsart"
    _attr_icon = "mdi:tune-variant"
    _attr_translation_key = "operating_mode"
    _attr_options = list(OPERATING_MODES)

    def __init__(self, monitor):
        self.monitor = monitor
        self._attr_unique_id = f"{monitor.entry.entry_id}_operating_mode"
        self._attr_device_info = v15_device_info(monitor)

    @property
    def current_option(self):
        return self.monitor.operating_mode

    async def async_select_option(self, option):
        await self.monitor.async_set_operating_mode(option)

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(self.monitor.subscribe(self.async_write_ha_state))
