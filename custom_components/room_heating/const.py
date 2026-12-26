"""Constants for Room Heating Scheduler."""
DOMAIN = "room_heating"
CONF_ROOM = "room_name"
CONF_CLIMATE = "climate_entity"
CONF_BATTERY = "battery_entity"
CONF_TRV_SENSOR_SELECTORS = "trv_temperature_sensor_selectors"
CONF_NOTIFY_HA_ACTION = "notify_ha_action"
CONF_NOTIFY_MOBILE_ACTION = "notify_mobile_action"
CONF_NOTIFY_ALEXA_ACTION = "notify_alexa_action"
CONF_COMFORT = "comfort_temperature"
CONF_ECO = "eco_temperature"
CONF_SCHEDULE = "schedule"
CONF_HOLIDAY_SCHEDULE = "holiday_schedule"
CONF_VACATION = "vacation"
CONF_VACATION_TEMP = "vacation_temperature"

DEFAULT_SCHEDULE = {
    str(i): [
        {"start": "06:30", "end": "08:30", "temperature": 21.0},
        {"start": "17:00", "end": "22:30", "temperature": 21.0},
    ]
    for i in range(5)
}
DEFAULT_SCHEDULE.update({
    "5": [{"start": "08:00", "end": "23:00", "temperature": 21.0}],
    "6": [{"start": "08:00", "end": "22:30", "temperature": 21.0}],
})

# School holidays use their own editable weekly plan. New rooms start with a
# copy of the regular plan, which can then be adjusted independently.
DEFAULT_HOLIDAY_SCHEDULE = {
    day: [dict(period) for period in periods]
    for day, periods in DEFAULT_SCHEDULE.items()
}

CONF_SCHOOL_HOLIDAYS_ENABLED = "school_holidays_enabled"
CONF_SCHOOL_HOLIDAYS_STATE = "school_holidays_state"

SCHOOL_HOLIDAY_STATES = {
    "BW": "Baden-Württemberg",
    "BY": "Bayern",
    "BE": "Berlin",
    "BB": "Brandenburg",
    "HB": "Bremen",
    "HH": "Hamburg",
    "HE": "Hessen",
    "MV": "Mecklenburg-Vorpommern",
    "NI": "Niedersachsen",
    "NW": "Nordrhein-Westfalen",
    "RP": "Rheinland-Pfalz",
    "SL": "Saarland",
    "SN": "Sachsen",
    "ST": "Sachsen-Anhalt",
    "SH": "Schleswig-Holstein",
    "TH": "Thüringen",
}
