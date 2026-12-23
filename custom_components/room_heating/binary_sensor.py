"""Heating diagnostic warning binary sensor."""
from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_ROOM, DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([HeatingWarningBinarySensor(coordinator)])


class HeatingWarningBinarySensor(CoordinatorEntity, BinarySensorEntity):
    _attr_has_entity_name = True
    _attr_name = "Heizungswarnung"
    _attr_icon = "mdi:alert-circle"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self.coordinator = coordinator
        self._attr_unique_id = coordinator.entry.entry_id + "_heating_warning"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)},
            name=coordinator.entry.data[CONF_ROOM],
            manufacturer="Room Heating",
            model="Schedule controller",
        )

    @property
    def is_on(self):
        return bool((self.coordinator.data or {}).get("diagnostic_warning", False))
