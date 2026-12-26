"""Room heating sensors."""
from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_COMFORT, CONF_ECO, CONF_ROOM, CONF_SCHEDULE, CONF_HOLIDAY_SCHEDULE, CONF_VACATION_TEMP, CONF_SCHOOL_HOLIDAYS_ENABLED, CONF_SCHOOL_HOLIDAYS_STATE, DOMAIN

async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([TargetSensor(coordinator), ModeSensor(coordinator), CurrentTemperatureSensor(coordinator), DeviationSensor(coordinator), DiagnosticSensor(coordinator), BatterySensor(coordinator)])

class Base(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    def __init__(self, coordinator):
        super().__init__(coordinator)
        self.coordinator = coordinator
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)},
            name=coordinator.entry.data[CONF_ROOM],
            manufacturer="Room Heating",
            model="Schedule controller",
        )

class TargetSensor(Base):
    _attr_name = "Heiz-Solltemperatur"
    _attr_native_unit_of_measurement = "°C"
    _attr_icon = "mdi:thermometer"
    @property
    def unique_id(self): return self.coordinator.entry.entry_id + "_target"
    @property
    def native_value(self): return (self.coordinator.data or {}).get("target")
    @property
    def extra_state_attributes(self):
        o = self.coordinator.opts
        return {
            "entry_id": self.coordinator.entry.entry_id,
            "room_name": o.get(CONF_ROOM),
            "climate_entity": o.get("climate_entity"),
            "comfort_temperature": o.get(CONF_COMFORT, 21),
            "eco_temperature": o.get(CONF_ECO, 17),
            "vacation_temperature": o.get(CONF_VACATION_TEMP, 16),
            "vacation": self.coordinator.vacation,
            "manual_vacation": self.coordinator.vacation,
            "school_holidays_enabled": o.get(CONF_SCHOOL_HOLIDAYS_ENABLED, False),
            "school_holidays_state": o.get(CONF_SCHOOL_HOLIDAYS_STATE),
            "school_holidays_active": bool((self.coordinator.data or {}).get("school_holidays_active", False)),
            "holiday_schedule": self.coordinator.holiday_schedule(),
            "school_holidays_source": "https://schulferiendaten.de/",
            "schedule_status": self.coordinator.status,
            "manual_override": bool((self.coordinator.data or {}).get("manual_override", False)),
            "schedule": self.coordinator.schedule(),
        }

class ModeSensor(Base):
    _attr_name = "Aktives Heizprofil"
    _attr_icon = "mdi:calendar-clock"
    @property
    def unique_id(self): return self.coordinator.entry.entry_id + "_mode"
    @property
    def native_value(self): return (self.coordinator.data or {}).get("status", "unknown")

class CurrentTemperatureSensor(Base):
    _attr_name = "Raum-Isttemperatur"
    _attr_native_unit_of_measurement = "°C"
    _attr_icon = "mdi:thermometer"
    @property
    def unique_id(self): return self.coordinator.entry.entry_id + "_current_temperature"
    @property
    def native_value(self): return (self.coordinator.data or {}).get("current_temperature")


class DeviationSensor(Base):
    _attr_name = "Temperaturabweichung"
    _attr_native_unit_of_measurement = "°C"
    _attr_icon = "mdi:thermometer-alert"
    @property
    def unique_id(self): return self.coordinator.entry.entry_id + "_temperature_deviation"
    @property
    def native_value(self): return (self.coordinator.data or {}).get("temperature_deviation")


class DiagnosticSensor(Base):
    _attr_name = "Heizungsdiagnose"
    _attr_icon = "mdi:message-alert"
    @property
    def unique_id(self): return self.coordinator.entry.entry_id + "_diagnostic"
    @property
    def native_value(self): return (self.coordinator.data or {}).get("diagnostic", "Noch keine Diagnose")
    @property
    def extra_state_attributes(self):
        data = self.coordinator.data or {}
        return {
            "warning": data.get("diagnostic_warning", False),
            "heating_blocked_by": data.get("heating_blocked_by"),
            "hvac_action": data.get("hvac_action"),
            "trv_temperature_sources": data.get("trv_temperature_sources", []),
            "school_holidays_active": data.get("school_holidays_active", False),
            "school_holidays_error": data.get("school_holidays_error"),
        }

class BatterySensor(Base):
    _attr_name = "TRV-Batteriestand"
    _attr_native_unit_of_measurement = "%"
    _attr_icon = "mdi:battery"
    @property
    def unique_id(self): return self.coordinator.entry.entry_id + "_battery_level"
    @property
    def native_value(self): return (self.coordinator.data or {}).get("battery_level")
