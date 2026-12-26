"""Config and options flows for Room Heating Scheduler."""
from __future__ import annotations

import json
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector

from .const import (
    CONF_BATTERY, CONF_CLIMATE, CONF_COMFORT, CONF_ECO, CONF_SCHEDULE, CONF_HOLIDAY_SCHEDULE,
    CONF_VACATION_TEMP, CONF_TRV_SENSOR_SELECTORS, CONF_NOTIFY_HA_ACTION,
    CONF_NOTIFY_MOBILE_ACTION, CONF_NOTIFY_ALEXA_ACTION, CONF_SCHOOL_HOLIDAYS_ENABLED,
    CONF_SCHOOL_HOLIDAYS_STATE, SCHOOL_HOLIDAY_STATES, DEFAULT_SCHEDULE, DEFAULT_HOLIDAY_SCHEDULE, DOMAIN
)
from .validation import build_options_payload, validate_room_name, validate_schedule

DAY_NAMES = {
    "0": "Montag", "1": "Dienstag", "2": "Mittwoch",
    "3": "Donnerstag", "4": "Freitag", "5": "Samstag", "6": "Sonntag"
}


def _schedule_from_input(user_input, prefix="day"):
    return validate_schedule({
        day: json.loads(user_input[f"{prefix}_{day}"]) for day in DAY_NAMES
    })


def _schedule_text(schedule, day):
    return json.dumps(schedule.get(day, []), ensure_ascii=False, separators=(",", ":"))


def _climate_selector():
    """Offer any Home Assistant climate entity."""
    return selector.EntitySelector(
        selector.EntitySelectorConfig(domain="climate")
    )


def _battery_sensor_selector():
    """Only offer sensors explicitly classified as battery percentage sensors."""
    return selector.EntitySelector(
        selector.EntitySelectorConfig(
            filter=[{"domain": "sensor", "device_class": "battery"}]
        )
    )


def _trv_sensor_selector():
    """Allow manual selection of one or more TRVZB temperature-source selectors."""
    return selector.EntitySelector(
        selector.EntitySelectorConfig(
            domain="select",
            multiple=True,
        )
    )


def _optional_field(key, current):
    """Avoid passing invalid None defaults to Home Assistant selectors."""
    if key in current and current[key] is not None:
        return vol.Optional(key, default=current[key])
    return vol.Optional(key)



class RoomHeatingConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input:
            try:
                room_name = validate_room_name(user_input["room_name"])
            except (ValueError, TypeError):
                errors["base"] = "invalid_room_name"
            if not errors and not user_input[CONF_CLIMATE].startswith("climate."):
                errors["base"] = "invalid_climate"
            if (
                not errors
                and user_input.get(CONF_SCHOOL_HOLIDAYS_ENABLED)
                and not user_input.get(CONF_SCHOOL_HOLIDAYS_STATE)
            ):
                errors["base"] = "school_holidays_state_required"
            if not errors:
                await self.async_set_unique_id(
                    room_name.lower() + "_" + user_input[CONF_CLIMATE]
                )
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=room_name,
                    data={
                        **user_input,
                        "room_name": room_name,
                        CONF_SCHEDULE: DEFAULT_SCHEDULE,
                        CONF_HOLIDAY_SCHEDULE: DEFAULT_HOLIDAY_SCHEDULE,
                        CONF_SCHOOL_HOLIDAYS_ENABLED: bool(
                            user_input.get(CONF_SCHOOL_HOLIDAYS_ENABLED, False)
                        ),
                        CONF_SCHOOL_HOLIDAYS_STATE: (
                            user_input.get(CONF_SCHOOL_HOLIDAYS_STATE)
                            if user_input.get(CONF_SCHOOL_HOLIDAYS_ENABLED)
                            else None
                        ),
                    },
                )

        return self.async_show_form(
            step_id="user", data_schema=self._user_schema(), errors=errors
        )

    @staticmethod
    def _user_schema():
        return vol.Schema({
            vol.Required("room_name"): str,
            vol.Required(CONF_CLIMATE): _climate_selector(),
            vol.Optional(CONF_BATTERY): _battery_sensor_selector(),
            vol.Optional(CONF_TRV_SENSOR_SELECTORS): _trv_sensor_selector(),
            vol.Optional(CONF_NOTIFY_HA_ACTION): selector.ActionSelector(),
            vol.Optional(CONF_NOTIFY_MOBILE_ACTION): selector.ActionSelector(),
            vol.Optional(CONF_NOTIFY_ALEXA_ACTION): selector.ActionSelector(),
            vol.Required(CONF_COMFORT, default=21.0): vol.All(vol.Coerce(float), vol.Range(min=5, max=30)),
            vol.Required(CONF_ECO, default=17.0): vol.All(vol.Coerce(float), vol.Range(min=5, max=30)),
            vol.Optional(CONF_SCHOOL_HOLIDAYS_ENABLED, default=False): bool,
            vol.Optional(CONF_SCHOOL_HOLIDAYS_STATE): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[{"value": code, "label": name} for code, name in SCHOOL_HOLIDAY_STATES.items()],
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
        })

    @staticmethod
    def async_get_options_flow(config_entry):
        return RoomHeatingOptionsFlow()


class RoomHeatingOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        current = {**self.config_entry.data, **self.config_entry.options}
        schedule = current.get(CONF_SCHEDULE, DEFAULT_SCHEDULE)
        holiday_schedule = current.get(CONF_HOLIDAY_SCHEDULE, schedule)
        if user_input:
            if user_input.get(CONF_SCHOOL_HOLIDAYS_ENABLED) and not user_input.get(CONF_SCHOOL_HOLIDAYS_STATE):
                return self.async_show_form(
                    step_id="init", data_schema=self._schema({**current, **user_input}, schedule, holiday_schedule),
                    errors={"base": "school_holidays_state_required"}
                )
            try:
                parsed = _schedule_from_input(user_input)
                parsed_holiday = _schedule_from_input(user_input, "holiday_day")
            except (ValueError, TypeError, KeyError, json.JSONDecodeError):
                return self.async_show_form(
                    step_id="init", data_schema=self._schema({**current, **user_input}, schedule, holiday_schedule),
                    errors={"base": "invalid_schedule"}
                )
            return self.async_create_entry(
                data=build_options_payload(user_input, current, parsed, parsed_holiday)
            )
        return self.async_show_form(step_id="init", data_schema=self._schema(current, schedule, holiday_schedule))

    def _schema(self, current, schedule, holiday_schedule=None):
        holiday_schedule = holiday_schedule or current.get(
            CONF_HOLIDAY_SCHEDULE,
            current.get(CONF_SCHEDULE, DEFAULT_HOLIDAY_SCHEDULE),
        )
        fields = {
            vol.Required(CONF_CLIMATE, default=current.get(CONF_CLIMATE)): _climate_selector(),
            _optional_field(CONF_BATTERY, current): _battery_sensor_selector(),
            vol.Optional(CONF_TRV_SENSOR_SELECTORS, default=current.get(CONF_TRV_SENSOR_SELECTORS, [])): _trv_sensor_selector(),
            vol.Optional(CONF_NOTIFY_HA_ACTION, default=current.get(CONF_NOTIFY_HA_ACTION, [])): selector.ActionSelector(),
            vol.Optional(CONF_NOTIFY_MOBILE_ACTION, default=current.get(CONF_NOTIFY_MOBILE_ACTION, [])): selector.ActionSelector(),
            vol.Optional(CONF_NOTIFY_ALEXA_ACTION, default=current.get(CONF_NOTIFY_ALEXA_ACTION, [])): selector.ActionSelector(),
            vol.Required(CONF_COMFORT, default=current.get(CONF_COMFORT, 21.0)): vol.All(vol.Coerce(float), vol.Range(min=5, max=30)),
            vol.Required(CONF_ECO, default=current.get(CONF_ECO, 17.0)): vol.All(vol.Coerce(float), vol.Range(min=5, max=30)),
            vol.Required(CONF_VACATION_TEMP, default=current.get(CONF_VACATION_TEMP, 16.0)): vol.All(vol.Coerce(float), vol.Range(min=5, max=25)),
            vol.Optional(CONF_SCHOOL_HOLIDAYS_ENABLED, default=current.get(CONF_SCHOOL_HOLIDAYS_ENABLED, False)): bool,
            _optional_field(CONF_SCHOOL_HOLIDAYS_STATE, current): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[{"value": code, "label": name} for code, name in SCHOOL_HOLIDAY_STATES.items()],
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
        }
        for day, name in DAY_NAMES.items():
            fields[vol.Required(f"day_{day}", default=current.get(f"day_{day}", _schedule_text(schedule, day)))] = str
        for day, name in DAY_NAMES.items():
            fields[vol.Required(f"holiday_day_{day}", default=current.get(f"holiday_day_{day}", _schedule_text(holiday_schedule, day)))] = str
        return vol.Schema(fields)
