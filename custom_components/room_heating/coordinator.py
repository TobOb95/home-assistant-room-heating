"""Schedule engine for Room Heating Scheduler."""
from __future__ import annotations

from datetime import datetime, timedelta
import json
import math
import logging

from homeassistant.util import dt as dt_util
from homeassistant.core import Context
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.helpers.script import Script, async_validate_actions_config
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_BATTERY,
    CONF_CLIMATE,
    CONF_ECO,
    CONF_SCHEDULE,
    CONF_HOLIDAY_SCHEDULE,
    CONF_TRV_SENSOR_SELECTORS,
    CONF_NOTIFY_HA_ACTION,
    CONF_NOTIFY_MOBILE_ACTION,
    CONF_NOTIFY_ALEXA_ACTION,
    CONF_VACATION,
    CONF_VACATION_TEMP,
    CONF_SCHOOL_HOLIDAYS_ENABLED,
    CONF_SCHOOL_HOLIDAYS_STATE,
    DEFAULT_SCHEDULE,
    DEFAULT_HOLIDAY_SCHEDULE,
)
from .validation import validate_schedule
from .validation import (
    target_for_schedule,
    schedule_context,
    temperature_deviation_diagnostic,
    trv_temperature_source_warnings,
    thermostat_availability_diagnostic,
    diagnostic_warning_started,
    run_notification_channels,
    battery_sensor_warning,
    school_holiday_active,
    school_holiday_cache_payload,
    restore_school_holiday_cache,
    validate_school_holidays,
    school_holiday_refresh_due,
    target_needs_update,
    clamp_target_temperature,
    restore_deviation_state,
    deviation_state_payload,
    deviation_observation_needs_reset,
    parse_room_temperature,
    parse_manual_temperature,
    temperature_trend_delta,
    diagnostic_has_actionable_error,
    format_diagnostic_notification,
)

_LOGGER = logging.getLogger(__name__)


class RoomHeatingCoordinator(DataUpdateCoordinator):
    """Coordinate one room heating schedule."""

    def __init__(self, hass, entry):
        super().__init__(
            hass,
            _LOGGER,
            name=f"Room Heating {entry.data.get('room_name', entry.title)}",
        )
        self.hass = hass
        self.entry = entry
        self.vacation = bool(entry.options.get(CONF_VACATION, False))
        self.options_snapshot = dict(entry.options)
        self.last_target = None
        self.manual_target = None
        self.manual_context = None
        self.status = "unknown"
        (self._deviation_since, self._deviation_direction, self._deviation_target) = restore_deviation_state(entry.options)
        self._last_diagnostic_warning = False
        self._temperature_samples = []
        self._last_mobile_error = False
        self._school_holidays = []
        self._school_holidays_last_fetch = None
        self._school_holidays_active = False
        self._school_holidays_error = None
        self._school_holidays_state_code = None
        self._restore_school_holiday_cache()

    def _restore_school_holiday_cache(self):
        """Restore validated holiday data saved for the currently selected state."""
        (
            self._school_holidays,
            self._school_holidays_last_fetch,
            self._school_holidays_state_code,
        ) = restore_school_holiday_cache(
            self.entry.options,
            self.entry.options.get(CONF_SCHOOL_HOLIDAYS_STATE),
        )

    def _persist_school_holiday_cache(self):
        """Persist the current validated holiday cache and its fetch timestamp."""
        payload = {
            "_school_holidays_cache": school_holiday_cache_payload(
                self._school_holidays, self._school_holidays_state_code
            ),
            "_school_holidays_fetched_at": (
                self._school_holidays_last_fetch.isoformat()
                if self._school_holidays_last_fetch else None
            ),
            "_school_holidays_cache_state": self._school_holidays_state_code,
        }
        if any(self.entry.options.get(key) != value for key, value in payload.items()):
            self.update_options({**self.entry.options, **payload})

    def _record_temperature_sample(self, now, temperature):
        """Keep a short in-memory trend for the current room temperature."""
        self._temperature_samples.append((now, temperature))
        cutoff = now - timedelta(minutes=45)
        self._temperature_samples = [
            (sample_time, value)
            for sample_time, value in self._temperature_samples
            if sample_time >= cutoff
        ]

    def _set_deviation_state(self, started, direction, target):
        """Update and persist the deviation timer only when its state changes."""
        if started is None:
            self._temperature_samples.clear()
        self._deviation_since = started
        self._deviation_direction = direction
        self._deviation_target = target
        payload = deviation_state_payload(started, direction, target)
        if any(self.entry.options.get(key) != value for key, value in payload.items()):
            self.update_options({**self.entry.options, **payload})

    @property
    def opts(self):
        return {**self.entry.data, **self.entry.options}

    def update_options(self, options):
        """Persist service changes and mark them as already applied live."""
        self.options_snapshot = dict(options)
        self.hass.config_entries.async_update_entry(self.entry, options=options)

    def schedule(self):
        schedule = self.opts.get(CONF_SCHEDULE, DEFAULT_SCHEDULE)

        if isinstance(schedule, str):
            try:
                schedule = json.loads(schedule)
            except (ValueError, TypeError):
                schedule = DEFAULT_SCHEDULE

        try:
            return validate_schedule(schedule)
        except (ValueError, TypeError, KeyError):
            _LOGGER.error("Invalid schedule stored for %s; using default", self.entry.entry_id)
            return DEFAULT_SCHEDULE

    def holiday_schedule(self):
        schedule = self.opts.get(
            CONF_HOLIDAY_SCHEDULE,
            self.opts.get(CONF_SCHEDULE, DEFAULT_HOLIDAY_SCHEDULE),
        )
        if isinstance(schedule, str):
            try:
                schedule = json.loads(schedule)
            except (ValueError, TypeError):
                schedule = DEFAULT_HOLIDAY_SCHEDULE
        try:
            return validate_schedule(schedule)
        except (ValueError, TypeError, KeyError):
            _LOGGER.error("Invalid holiday schedule stored for %s; using default", self.entry.entry_id)
            return DEFAULT_HOLIDAY_SCHEDULE

    def target_temperature(self, now=None):
        now = now or dt_util.now()
        options = self.opts
        return target_for_schedule(
            self.schedule(),
            now,
            options.get(CONF_ECO, 17),
            self.vacation,
            options.get(CONF_VACATION_TEMP, 16),
            self._school_holidays_active,
            self.holiday_schedule(),
        )

    def _target_context(self, now=None):
        """Identify the current schedule slot so manual changes expire at its end."""
        now = now or dt_util.now()
        options = self.opts
        return schedule_context(
            self.schedule(),
            now,
            options.get(CONF_ECO, 17),
            self.vacation,
            options.get(CONF_VACATION_TEMP, 16),
            self._school_holidays_active,
            self.holiday_schedule(),
        )

    async def _async_refresh_school_holidays(self, now):
        """Fetch and cache the selected state's school holidays at most daily."""
        options = self.opts
        state_code = options.get(CONF_SCHOOL_HOLIDAYS_STATE)
        if not options.get(CONF_SCHOOL_HOLIDAYS_ENABLED) or not state_code:
            self._school_holidays_active = False
            self._school_holidays_error = None
            self._school_holidays = []
            self._school_holidays_state_code = None
            self._school_holidays_last_fetch = None
            self._persist_school_holiday_cache()
            return

        if state_code != self._school_holidays_state_code:
            self._school_holidays = []
            self._school_holidays_active = False
            self._school_holidays_error = None
            self._school_holidays_last_fetch = None
            self._school_holidays_state_code = state_code
            self._persist_school_holiday_cache()

        due = school_holiday_refresh_due(
            self._school_holidays_last_fetch,
            now,
            last_error=bool(self._school_holidays_error),
        )
        if due:
            self._school_holidays_last_fetch = now
            url = f"https://schulferiendaten.de/api/v1/ferien/{state_code.lower()}.json"
            try:
                session = async_get_clientsession(self.hass)
                async with session.get(url, timeout=10) as response:
                    response.raise_for_status()
                    payload = await response.json()
                self._school_holidays = validate_school_holidays(payload, state_code)
                self._school_holidays_error = None
                self._persist_school_holiday_cache()
            except Exception as err:
                self._school_holidays_error = str(err)
                _LOGGER.warning(
                    "Could not refresh school holidays for %s: %s",
                    state_code,
                    err,
                )

        self._school_holidays_active = school_holiday_active(
            self._school_holidays, now.date()
        )

    async def async_set_manual_temperature(self, temperature):
        """Apply a temporary target until the active schedule slot changes."""
        requested_temperature = parse_manual_temperature(temperature)
        self.manual_target = requested_temperature
        self.manual_context = self._target_context()
        await self.async_update()

    async def _async_notify_diagnostic(self, warning, message, current_temperature=None, target=None):
        """Run configured channels for new warnings and actual mobile-push errors."""
        notify_warning = diagnostic_warning_started(self._last_diagnostic_warning, warning)
        self._last_diagnostic_warning = bool(warning)
        actual_error = diagnostic_has_actionable_error(message)
        notify_mobile = diagnostic_warning_started(self._last_mobile_error, actual_error)
        self._last_mobile_error = actual_error
        if not notify_warning and not notify_mobile:
            return

        variables = {
            "room_name": self.entry.data.get("room_name", self.entry.title),
            "notification_title": None,
            "message": message,
            "diagnostic": message,
            "current_temperature": current_temperature,
            "target_temperature": target,
        }
        notification_title, notification_message = format_diagnostic_notification(
            variables["room_name"], message
        )
        variables["notification_title"] = notification_title
        variables["message"] = notification_message
        variables["is_actual_error"] = actual_error

        async def run_channel(label, sequence):
            # ActionSelector stores raw dictionaries. Apply Home Assistant's
            # script schema so data strings become templates before execution.
            sequence = cv.SCRIPT_SCHEMA(sequence)
            validated_sequence = await async_validate_actions_config(
                self.hass, sequence
            )
            script = Script(
                self.hass,
                validated_sequence,
                f"Room Heating {label} notification",
                "room_heating",
            )
            await script.async_run(variables, context=Context())

        def log_channel_error(label, err):
            _LOGGER.error(
                "Could not run %s notification action: %s",
                label,
                err,
                exc_info=(type(err), err, err.__traceback__),
            )

        channels = []
        if notify_warning or notify_mobile:
            channels.append(("Home Assistant", self.opts.get(CONF_NOTIFY_HA_ACTION) or []))
        if notify_mobile:
            channels.append(("mobile", self.opts.get(CONF_NOTIFY_MOBILE_ACTION) or []))
        if notify_warning:
            channels.append(("Alexa", self.opts.get(CONF_NOTIFY_ALEXA_ACTION) or []))
        await run_notification_channels(channels, run_channel, log_channel_error)

    async def async_update(self, now=None):
        now = now or dt_util.now()
        await self._async_refresh_school_holidays(now)
        scheduled_target, status = self.target_temperature(now)
        context = self._target_context(now)
        if self.manual_target is not None and context != self.manual_context:
            self.manual_target = None
            self.manual_context = None
        target = self.manual_target if self.manual_target is not None else scheduled_target
        climate_entity = self.opts[CONF_CLIMATE]
        state = self.hass.states.get(climate_entity)

        if state is None or state.state in ("unknown", "unavailable"):
            # An unavailable thermostat interrupts the deviation observation period.
            self._set_deviation_state(None, None, None)
            diagnostic, diagnostic_warning = thermostat_availability_diagnostic(
                state.state if state is not None else None
            )

            # Keep independent TRV and battery diagnostics visible even when
            # the room thermostat itself is unavailable.
            trv_sensor_status = []
            for selector_entity in self.opts.get(CONF_TRV_SENSOR_SELECTORS, []):
                selector_state = self.hass.states.get(selector_entity)
                friendly_name = (
                    selector_state.attributes.get("friendly_name", selector_entity)
                    if selector_state is not None
                    else selector_entity
                )
                trv_sensor_status.append({
                    "entity_id": selector_entity,
                    "state": selector_state.state if selector_state is not None else "unavailable",
                    "name": friendly_name,
                })

            for message in trv_temperature_source_warnings(trv_sensor_status):
                diagnostic = f"{diagnostic}; {message}"
                diagnostic_warning = True

            battery_entity = self.opts.get(CONF_BATTERY)
            battery_state = self.hass.states.get(battery_entity) if battery_entity else None
            battery_value = battery_state.state if battery_state is not None else None
            battery_level = None
            if battery_value not in (None, "unknown", "unavailable"):
                try:
                    battery_level = float(battery_value)
                except (TypeError, ValueError):
                    battery_level = None

            battery_message = battery_sensor_warning(battery_entity, battery_value)
            if battery_message:
                diagnostic = f"{diagnostic}; {battery_message}"
                diagnostic_warning = True
            if battery_message is None and battery_level is not None and battery_level <= 20:
                diagnostic = f"{diagnostic}; TRV-Batterie niedrig: {battery_level:.0f} %"
                diagnostic_warning = True

            self.status = "unavailable"
            self.async_set_updated_data({
                "target": target,
                "status": "unavailable",
                "manual_override": self.manual_target is not None,
                "school_holidays_active": self._school_holidays_active,
                "school_holidays_error": self._school_holidays_error,
                "diagnostic": diagnostic,
                "diagnostic_warning": diagnostic_warning,
                "battery_level": battery_level,
                "trv_temperature_sources": trv_sensor_status,
            })
            await self._async_notify_diagnostic(diagnostic_warning, diagnostic, target=target)
            return

        requested_target = target
        current_temperature = None
        try:
            target, target_limited = clamp_target_temperature(
                target,
                state.attributes.get("min_temp"),
                state.attributes.get("max_temp"),
            )
            current_target = state.attributes.get("temperature")
            current_temperature = state.attributes.get("current_temperature")
            battery_entity = self.opts.get(CONF_BATTERY)
            battery_state = self.hass.states.get(battery_entity) if battery_entity else None
            battery_value = battery_state.state if battery_state is not None else None
            battery_level = None
            if battery_value not in (None, "unknown", "unavailable"):
                try:
                    battery_level = float(battery_value)
                except (TypeError, ValueError):
                    battery_level = None
            battery_sensor_diagnostic = battery_sensor_warning(battery_entity, battery_value)
            heating_blocked_by = state.attributes.get("heating_blocked_by")
            hvac_action = state.attributes.get("hvac_action")
            current_temperature_value = parse_room_temperature(current_temperature)
            current_temperature = current_temperature_value

            deviation = (
                round(current_temperature_value - float(target), 1)
                if current_temperature_value is not None
                else None
            )
            diagnostic_messages = []
            diagnostic_warning = False
            if target_limited:
                diagnostic_messages.append(
                    f"Gewünschte Solltemperatur {float(requested_target):.1f} °C "
                    f"liegt außerhalb des Thermostatbereichs; verwendet werden "
                    f"{target:.1f} °C"
                )
                diagnostic_warning = True

            if heating_blocked_by:
                self._set_deviation_state(None, None, None)
                thermostat_message, thermostat_warning = thermostat_availability_diagnostic(
                    state.state, heating_blocked_by
                )
                if thermostat_message:
                    diagnostic_messages.append(thermostat_message)
                diagnostic_warning = diagnostic_warning or thermostat_warning
            elif current_temperature_value is None:
                self._set_deviation_state(None, None, None)
                diagnostic_messages.append(
                    "Raumtemperatur des ausgewählten Thermostats nicht verfügbar oder ungültig"
                )
                diagnostic_warning = True
            elif not 5 <= current_temperature_value <= 40:
                self._set_deviation_state(None, None, None)
                diagnostic_messages.append("Unplausibler Raumtemperaturwert")
                diagnostic_warning = True
            elif abs(deviation) >= 1.5:
                direction = "warm" if deviation > 0 else "cold"
                if deviation_observation_needs_reset(
                    self._deviation_since,
                    self._deviation_direction,
                    self._deviation_target,
                    direction,
                    float(target),
                ):
                    # A new target or deviation direction needs a fresh trend.
                    self._temperature_samples.clear()
                    # Let the room react to a new effective setpoint before
                    # starting the sustained-deviation observation window.
                    self._set_deviation_state(
                        now + timedelta(minutes=15), direction, float(target)
                    )

                elapsed_minutes = (now - self._deviation_since).total_seconds() / 60
                self._record_temperature_sample(now, current_temperature_value)
                trend_delta = temperature_trend_delta(self._temperature_samples, now)
                deviation_message, deviation_warning = temperature_deviation_diagnostic(
                    deviation, elapsed_minutes, trend_delta, hvac_action
                )
                if deviation_warning:
                    deviation_message = (
                        f"{deviation_message}: Ist {current_temperature_value:.1f} °C, "
                        f"Soll {float(target):.1f} °C"
                    )
                diagnostic_messages.append(deviation_message)
                diagnostic_warning = diagnostic_warning or deviation_warning
            else:
                self._set_deviation_state(None, None, None)

            diagnostic = "; ".join(diagnostic_messages) or "Keine Auffälligkeit"

            trv_sensor_status = []
            for selector_entity in self.opts.get(CONF_TRV_SENSOR_SELECTORS, []):
                selector_state = self.hass.states.get(selector_entity)
                friendly_name = (
                    selector_state.attributes.get("friendly_name", selector_entity)
                    if selector_state is not None
                    else selector_entity
                )
                selector_value = (
                    selector_state.state
                    if selector_state is not None
                    else "unavailable"
                )
                trv_sensor_status.append({
                    "entity_id": selector_entity,
                    "state": selector_value,
                    "name": friendly_name,
                })
            
            for message in trv_temperature_source_warnings(trv_sensor_status):
                diagnostic = f"{diagnostic}; {message}" if diagnostic_warning else message
                diagnostic_warning = True

            if battery_sensor_diagnostic:
                diagnostic = f"{diagnostic}; {battery_sensor_diagnostic}" if diagnostic_warning else battery_sensor_diagnostic
                diagnostic_warning = True

            if battery_sensor_diagnostic is None and battery_level is not None and battery_level <= 20:
                battery_message = f"TRV-Batterie niedrig: {battery_level:.0f} %"
                diagnostic = f"{diagnostic}; {battery_message}" if diagnostic_warning else battery_message
                diagnostic_warning = True

            if target_needs_update(self.last_target, current_target, target):
                await self.hass.services.async_call(
                    "climate",
                    "set_temperature",
                    {
                        "entity_id": climate_entity,
                        "temperature": target,
                    },
                    blocking=True,
                )
                self.last_target = target

            self.async_set_updated_data({
                "target": target,
                "status": status,
                "manual_override": self.manual_target is not None,
                "school_holidays_active": self._school_holidays_active,
                "school_holidays_error": self._school_holidays_error,
                "current_temperature": current_temperature,
                "temperature_deviation": deviation,
                "diagnostic": diagnostic,
                "diagnostic_warning": diagnostic_warning,
                "heating_blocked_by": heating_blocked_by,
                "hvac_action": hvac_action,
                "battery_level": battery_level,
                "trv_temperature_sources": trv_sensor_status,
            })
            self.status = status
            await self._async_notify_diagnostic(
                diagnostic_warning, diagnostic, current_temperature, target
            )

        except Exception as err:
            _LOGGER.exception(
                "Could not update thermostat state for %s",
                climate_entity,
            )
            diagnostic = (
                f"Thermostat {climate_entity} konnte nicht korrekt aktualisiert werden: "
                f"{err}"
            )
            self.async_set_updated_data({
                "target": target,
                "status": "error",
                "manual_override": self.manual_target is not None,
                "school_holidays_active": self._school_holidays_active,
                "school_holidays_error": self._school_holidays_error,
                "diagnostic": diagnostic,
                "diagnostic_warning": True,
            })
            self.status = "error"
            await self._async_notify_diagnostic(
                True, diagnostic, current_temperature, target
            )

    async def async_set_vacation(self, enabled):
        """Set vacation mode and persist it."""
        enabled = bool(enabled)

        options = {
            **self.entry.options,
            CONF_VACATION: enabled,
        }

        self.update_options(options)

        self.vacation = enabled
        await self.async_update()
