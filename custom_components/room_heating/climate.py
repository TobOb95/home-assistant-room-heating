"""Virtual climate entity for a Room Heating room."""
from __future__ import annotations

import math

from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACMode
from homeassistant.const import ATTR_TEMPERATURE
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_CLIMATE, CONF_ROOM, DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up the room's virtual climate entity."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([RoomHeatingClimate(coordinator)])


class RoomHeatingClimate(CoordinatorEntity, ClimateEntity):
    """Expose the scheduled room target as a controllable climate entity."""

    _attr_has_entity_name = True
    _attr_name = "Raumthermostat"
    _attr_hvac_modes = [HVACMode.HEAT]
    _attr_hvac_mode = HVACMode.HEAT
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE
    _attr_target_temperature_step = 0.5
    _attr_min_temp = 5
    _attr_max_temp = 30

    def __init__(self, coordinator):
        """Initialize the virtual thermostat."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_climate"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)},
            name=coordinator.entry.data[CONF_ROOM],
            manufacturer="Room Heating",
            model="Schedule controller",
        )

    @property
    def available(self):
        """Require both coordinator data and the selected source thermostat."""
        entity_id = self.coordinator.opts.get(CONF_CLIMATE)
        state = self.coordinator.hass.states.get(entity_id)
        return (
            self.coordinator.last_update_success
            and self.coordinator.data is not None
            and state is not None
            and state.state not in ("unknown", "unavailable")
        )

    @property
    def native_temperature_unit(self):
        """Use the Home Assistant configured unit for modern ClimateEntity APIs."""
        return self.coordinator.hass.config.units.temperature_unit

    @property
    def temperature_unit(self):
        """Compatibility with Home Assistant versions before native unit properties."""
        return self.coordinator.hass.config.units.temperature_unit

    @property
    def native_current_temperature(self):
        """Return the selected room thermostat's current temperature."""
        return self._source_current_temperature()

    @property
    def current_temperature(self):
        """Compatibility with Home Assistant versions before native temperature properties."""
        return self._source_current_temperature()

    def _source_current_temperature(self):
        """Read a finite room temperature from the selected source thermostat."""
        entity_id = self.coordinator.opts.get(CONF_CLIMATE)
        state = self.coordinator.hass.states.get(entity_id)
        if state is None:
            return None
        value = state.attributes.get("current_temperature")
        try:
            temperature = float(value)
        except (TypeError, ValueError):
            return None
        return temperature if math.isfinite(temperature) else None

    @property
    def native_target_temperature(self):
        """Return the effective Room Heating target."""
        return self._effective_target_temperature()

    @property
    def target_temperature(self):
        """Compatibility with Home Assistant versions before native temperature properties."""
        return self._effective_target_temperature()

    def _effective_target_temperature(self):
        """Return the current scheduled or temporary target."""
        data = self.coordinator.data or {}
        target = data.get("target")
        try:
            temperature = float(target)
        except (TypeError, ValueError):
            return None
        return temperature if math.isfinite(temperature) else None

    @property
    def min_temp(self):
        """Mirror the selected thermostat's lower temperature limit."""
        return self._thermostat_limit("min_temp", self._attr_min_temp)

    @property
    def max_temp(self):
        """Mirror the selected thermostat's upper temperature limit."""
        return self._thermostat_limit("max_temp", self._attr_max_temp)

    def _thermostat_limit(self, attribute, fallback):
        state = self.coordinator.hass.states.get(
            self.coordinator.opts.get(CONF_CLIMATE)
        )
        value = state.attributes.get(attribute) if state is not None else None
        try:
            limit = float(value) if value is not None else fallback
        except (TypeError, ValueError):
            return fallback
        return limit if math.isfinite(limit) else fallback

    async def async_set_temperature(self, **kwargs):
        """Apply a temporary target through the Room Heating scheduler."""
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            return
        await self.coordinator.async_set_manual_temperature(temperature)
