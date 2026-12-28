"""Validation helpers shared by config flows and services."""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timedelta


def validate_room_name(value):
    """Normalize a room name and reject blank or excessively long names."""
    if not isinstance(value, str):
        raise ValueError("room name must be text")
    name = value.strip()
    if not name:
        raise ValueError("room name cannot be blank")
    if len(name) > 64:
        raise ValueError("room name must be 64 characters or fewer")
    return name


def build_options_payload(user_input, current, parsed_schedule, parsed_holiday_schedule=None):
    """Build a complete options payload while preserving independent vacation mode."""
    return {
        "climate_entity": user_input["climate_entity"],
        "battery_entity": user_input.get("battery_entity"),
        "trv_temperature_sensor_selectors": user_input.get("trv_temperature_sensor_selectors", []),
        "notify_ha_action": user_input.get("notify_ha_action", []),
        "notify_mobile_action": user_input.get("notify_mobile_action", []),
        # Keep older saved actions even while the Alexa selector is hidden.
        "notify_alexa_action": current.get(
            "notify_alexa_action", user_input.get("notify_alexa_action", [])
        ),
        "comfort_temperature": float(user_input["comfort_temperature"]),
        "eco_temperature": float(user_input["eco_temperature"]),
        "vacation_temperature": float(user_input["vacation_temperature"]),
        "vacation": bool(current.get("vacation", False)),
        "_deviation_since": current.get("_deviation_since"),
        "_deviation_direction": current.get("_deviation_direction"),
        "_deviation_target": current.get("_deviation_target"),
        "_school_holidays_cache": current.get("_school_holidays_cache", []),
        "_school_holidays_fetched_at": current.get("_school_holidays_fetched_at"),
        "_school_holidays_cache_state": current.get("_school_holidays_cache_state"),
        "school_holidays_enabled": bool(user_input.get("school_holidays_enabled", False)),
        "school_holidays_state": (
            user_input.get("school_holidays_state")
            if user_input.get("school_holidays_enabled") else None
        ),
        "schedule": parsed_schedule,
        "holiday_schedule": (
            parsed_holiday_schedule
            if parsed_holiday_schedule is not None
            else current.get("holiday_schedule", parsed_schedule)
        ),
    }


def validate_schedule(value):
    """Parse and validate a complete seven-day schedule."""
    schedule = json.loads(value) if isinstance(value, str) else value
    if not isinstance(schedule, dict) or set(schedule) - set("0123456"):
        raise ValueError("schedule must contain weekdays 0 through 6")

    normalized = {}
    for day in map(str, range(7)):
        periods = schedule.get(day, [])
        if not isinstance(periods, list):
            raise ValueError("periods must be a list")
        checked = []
        for period in periods:
            if not isinstance(period, dict):
                raise ValueError("period must be an object")
            start, end = period.get("start"), period.get("end")
            if not isinstance(start, str) or not isinstance(end, str):
                raise ValueError("period times must be strings")
            start_minutes = _time_minutes(start)
            end_minutes = _time_minutes(end)
            temperature = float(period["temperature"])
            if start_minutes >= end_minutes:
                raise ValueError("period end must follow its start")
            if not 5 <= temperature <= 30:
                raise ValueError("temperature must be between 5 and 30")
            enabled = period.get("enabled", True)
            if not isinstance(enabled, bool):
                raise ValueError("period enabled flag must be a boolean")
            checked.append({
                "start": start,
                "end": end,
                "temperature": temperature,
                "enabled": enabled,
            })

        checked.sort(key=lambda period: period["start"])
        previous_end = -1
        for period in checked:
            start = _time_minutes(period["start"])
            if start < previous_end:
                raise ValueError("periods cannot overlap")
            previous_end = _time_minutes(period["end"])
        normalized[day] = checked
    return normalized


def _time_minutes(value):
    """Return minutes after midnight for a strict HH:MM value."""
    if len(value) != 5 or value[2] != ":":
        raise ValueError("time must use HH:MM")
    try:
        hour, minute = map(int, value.split(":"))
    except ValueError as err:
        raise ValueError("invalid time") from err
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("invalid time")
    return hour * 60 + minute


def target_for_schedule(
    schedule,
    now: datetime,
    eco_temperature: float,
    vacation: bool = False,
    vacation_temperature: float = 16,
    school_holiday: bool = False,
    holiday_schedule=None,
):
    """Resolve the target for the current local date and time."""
    if vacation:
        return float(vacation_temperature), "vacation"

    is_holiday = school_holiday and holiday_schedule is not None
    active_schedule = holiday_schedule if is_holiday else schedule
    day_periods = active_schedule.get(str(now.weekday()), [])
    current_time = now.strftime("%H:%M")
    for period in day_periods:
        if (
            period.get("enabled", True)
            and period["start"] <= current_time < period["end"]
        ):
            return float(period["temperature"]), "holiday_comfort" if is_holiday else "comfort"

    return float(eco_temperature), "holiday_eco" if is_holiday else "eco"


def schedule_context(schedule, now: datetime, eco_temperature: float, vacation: bool = False, vacation_temperature: float = 16, school_holiday: bool = False, holiday_schedule=None):
    """Identify the active schedule slot, including each distinct eco interval."""
    if vacation:
        return ("vacation", float(vacation_temperature))

    is_holiday = school_holiday and holiday_schedule is not None
    active_schedule = holiday_schedule if is_holiday else schedule
    periods = [
        period for period in active_schedule.get(str(now.weekday()), [])
        if period.get("enabled", True)
    ]
    current_time = now.strftime("%H:%M")
    ended_periods = 0
    for index, period in enumerate(periods):
        if period["start"] <= current_time < period["end"]:
            return (
                "holiday_comfort" if is_holiday else "comfort", now.weekday(), index, period["start"], period["end"],
                float(period["temperature"]),
            )
        if period["end"] <= current_time:
            ended_periods += 1

    return ("holiday_eco" if is_holiday else "eco", now.weekday(), ended_periods, float(eco_temperature))


def temperature_trend_delta(samples, now, window_minutes=15):
    """Return the temperature change over a recent window when enough samples exist."""
    if not samples:
        return None
    cutoff = now - timedelta(minutes=window_minutes)
    baseline = [
        (sample_time, value)
        for sample_time, value in samples
        if sample_time <= cutoff
    ]
    if not baseline:
        return None
    baseline_time, baseline_value = max(baseline, key=lambda sample: sample[0])
    latest_time, latest_value = max(samples, key=lambda sample: sample[0])
    if (latest_time - baseline_time).total_seconds() < window_minutes * 60:
        return None
    return round(float(latest_value) - float(baseline_value), 2)


def temperature_deviation_diagnostic(
    deviation, elapsed_minutes, trend_delta=None, hvac_action=None
):
    """Describe a sustained deviation using recent temperature movement."""
    if abs(deviation) < 1.5:
        return "Keine Auffälligkeit", False
    if elapsed_minutes < 0:
        return "Reaktionszeit nach Sollwertänderung läuft", False
    if elapsed_minutes < 15:
        return f"Temperaturabweichung wird beobachtet: {deviation:+.1f} °C", False

    if deviation > 0:
        if trend_delta is not None and trend_delta <= -0.2:
            return (
                f"Raum kühlt in Richtung Solltemperatur ab ({trend_delta:+.1f} °C in 15 Minuten)",
                False,
            )
        if (trend_delta is not None and trend_delta >= 0.2) or hvac_action == "heating":
            return (
                f"Raum deutlich zu warm (Soll-Ist-Abweichung: {deviation:+.1f} °C)",
                True,
            )
        return (
            f"Raum liegt über Soll; natürliche Abkühlung wird beobachtet "
            f"(Soll-Ist-Abweichung: {deviation:+.1f} °C)",
            False,
        )

    if trend_delta is not None and trend_delta >= 0.2:
        return (
            f"Raum erwärmt sich in Richtung Solltemperatur ({trend_delta:+.1f} °C in 15 Minuten)",
            False,
        )
    return (
        f"Solltemperatur wird nicht erreicht (Soll-Ist-Abweichung: {deviation:+.1f} °C)",
        True,
    )




def parse_manual_temperature(value):
    """Parse a finite user-requested temperature."""
    try:
        temperature = float(value)
    except (TypeError, ValueError) as err:
        raise ValueError("Manual target temperature must be numeric") from err
    if not math.isfinite(temperature):
        raise ValueError("Manual target temperature must be finite")
    return temperature


def clamp_target_temperature(target, minimum=None, maximum=None):
    """Clamp a requested target to any valid finite climate temperature limits."""
    requested = float(target)
    if not math.isfinite(requested):
        raise ValueError("target temperature must be finite")

    try:
        minimum_value = float(minimum) if minimum is not None else None
    except (TypeError, ValueError):
        minimum_value = None
    try:
        maximum_value = float(maximum) if maximum is not None else None
    except (TypeError, ValueError):
        maximum_value = None

    if minimum_value is not None and not math.isfinite(minimum_value):
        minimum_value = None
    if maximum_value is not None and not math.isfinite(maximum_value):
        maximum_value = None
    if (
        minimum_value is not None
        and maximum_value is not None
        and minimum_value >= maximum_value
    ):
        minimum_value = maximum_value = None

    effective = requested
    if minimum_value is not None:
        effective = max(effective, minimum_value)
    if maximum_value is not None:
        effective = min(effective, maximum_value)
    return effective, effective != requested


def target_needs_update(last_target, current_target, target, tolerance=0.1):
    """Avoid re-sending a matching climate target after coordinator startup."""
    try:
        target_value = float(target)
        current_value = float(current_target)
    except (TypeError, ValueError):
        return True
    if not all(math.isfinite(value) for value in (target_value, current_value)):
        return True
    if last_target is None:
        return abs(current_value - target_value) >= tolerance
    try:
        last_value = float(last_target)
    except (TypeError, ValueError):
        return True
    if not math.isfinite(last_value):
        return True
    return (
        abs(last_value - target_value) >= tolerance
        or abs(current_value - target_value) >= tolerance
    )



def deviation_observation_needs_reset(started, previous_direction, previous_target, direction, target, tolerance=0.1):
    """Return whether a new sustained-deviation observation period is needed."""
    if started is None or previous_direction != direction or previous_target is None:
        return True
    try:
        previous_value = float(previous_target)
        target_value = float(target)
    except (TypeError, ValueError):
        return True
    if not math.isfinite(previous_value) or not math.isfinite(target_value):
        return True
    return abs(previous_value - target_value) >= tolerance


def restore_deviation_state(options):
    """Restore a persisted deviation timer, rejecting incomplete or invalid data."""
    try:
        started = datetime.fromisoformat(options.get("_deviation_since", ""))
        direction = options.get("_deviation_direction")
        target = float(options.get("_deviation_target"))
    except (TypeError, ValueError):
        return None, None, None
    if started.tzinfo is None or started.utcoffset() is None:
        return None, None, None
    if direction not in ("warm", "cold") or not math.isfinite(target):
        return None, None, None
    return started, direction, target


def deviation_state_payload(started, direction, target):
    """Return serializable option values for the active deviation timer."""
    if (
        started is None
        or started.tzinfo is None
        or started.utcoffset() is None
        or direction not in ("warm", "cold")
        or target is None
    ):
        return {"_deviation_since": None, "_deviation_direction": None, "_deviation_target": None}
    target_value = float(target)
    if not math.isfinite(target_value):
        return {"_deviation_since": None, "_deviation_direction": None, "_deviation_target": None}
    return {"_deviation_since": started.isoformat(), "_deviation_direction": direction, "_deviation_target": target_value}

def diagnostic_warning_started(previous_warning, warning):
    """Return whether a diagnostic warning has just transitioned to active."""
    return bool(warning and not previous_warning)


def diagnostic_has_actionable_error(diagnostic):
    """Return whether a diagnostic should trigger a mobile push notification."""
    actual_error_prefixes = (
        "Thermostat nicht verfügbar",
        "TRV-Temperaturquelle gestört:",
        "TRV-Temperaturquellen-Status nicht verfügbar:",
        "TRV-Batterie niedrig:",
        "Batteriesensor nicht verfügbar:",
        "Ungültiger Batteriewert:",
        "Gewünschte Solltemperatur ",
        "Raum deutlich zu warm",
        "Solltemperatur wird nicht erreicht",
        "Raumtemperatur des ausgewählten Thermostats nicht verfügbar",
        "Unplausibler Raumtemperaturwert",
    )
    for detail in str(diagnostic or "").split(";"):
        detail = detail.strip()
        if detail.startswith(actual_error_prefixes):
            return True
        if detail.startswith("Thermostat ") and "konnte nicht korrekt aktualisiert werden:" in detail:
            return True
    return False


def format_diagnostic_notification(room_name, diagnostic):
    """Build a readable notification while keeping the diagnostic sensor concise."""
    room_name = str(room_name or "Raum").strip() or "Raum"
    details = [part.strip() for part in str(diagnostic or "").split(";") if part.strip()]
    messages = []

    for detail in details:
        match = re.search(
            r"Soll-Ist-Abweichung: ([+-]?\d+(?:\.\d+)?) °C\): Ist "
            r"([+-]?\d+(?:\.\d+)?) °C, Soll ([+-]?\d+(?:\.\d+)?) °C$",
            detail,
        )
        if match and detail.startswith("Raum deutlich zu warm"):
            difference, current, target = (
                float(value.replace("+", "")) for value in match.groups()
            )
            messages.append(
                f"Der Raum ist weiterhin {_format_degrees(difference)} wärmer als eingestellt "
                f"(Ist {_format_degrees(current)}, Soll {_format_degrees(target)}). Prüfe, ob das "
                "Thermostat und das Heizventil korrekt reagieren."
            )
            continue
        if match and detail.startswith("Solltemperatur wird nicht erreicht"):
            difference, current, target = (
                float(value.replace("+", "")) for value in match.groups()
            )
            messages.append(
                f"Die Heizung erreicht den Sollwert noch nicht. Die Temperatur liegt "
                f"{_format_degrees(abs(difference))} darunter (Ist {_format_degrees(current)}, "
                f"Soll {_format_degrees(target)}). Prüfe Thermostat und Heizventil."
            )
            continue

        if detail == "Thermostat nicht verfügbar":
            messages.append(
                "Das Thermostat ist in Home Assistant gerade nicht erreichbar. "
                "Prüfe Verbindung und Stromversorgung."
            )
        elif detail.startswith("Heizung blockiert: "):
            blocker = detail.partition(": ")[2]
            translated = {
                "window": "ein geöffnetes Fenster",
                "open_window": "ein geöffnetes Fenster",
                "door": "eine geöffnete Tür",
                "open_door": "eine geöffnete Tür",
            }.get(blocker.lower())
            if translated:
                messages.append(f"Die Heizung ist wegen {translated} pausiert.")
            else:
                messages.append(
                    f"Die Heizung ist laut Thermostat blockiert (Status: {blocker})."
                )
        elif detail.startswith("TRV-Temperaturquelle gestört: "):
            source = detail.partition(": ")[2]
            if "(remote_source_offline)" in source:
                source = source.replace("(remote_source_offline)", "").strip()
                messages.append(
                    f"Die externe Temperaturquelle für {source} ist nicht erreichbar. "
                    "Prüfe Sensor und Verbindung."
                )
            elif "(local_temperature)" in source:
                source = source.replace("(local_temperature)", "").strip()
                messages.append(
                    f"{source} verwendet gerade wieder seine interne Temperaturmessung. "
                    "Prüfe die externe Temperaturquelle."
                )
            else:
                messages.append(f"Die TRVZB-Temperaturquelle ist gestört: {source}.")
        elif detail.startswith("TRV-Temperaturquellen-Status nicht verfügbar: "):
            source = detail.partition(": ")[2]
            messages.append(
                f"Der Status der TRVZB-Temperaturquelle {source} ist nicht verfügbar. "
                "Prüfe die Entität in Home Assistant."
            )
        elif detail.startswith("TRV-Batterie niedrig: "):
            messages.append(
                f"Die Batterie des Heizkörperthermostats ist niedrig "
                f"({detail.partition(': ')[2]}). Bitte bald wechseln."
            )
        elif detail.startswith("Batteriesensor nicht verfügbar: "):
            messages.append(
                f"Der ausgewählte Batteriesensor ({detail.partition(': ')[2]}) "
                "liefert gerade keinen Wert. Prüfe die Entität in Home Assistant."
            )
        elif detail.startswith("Ungültiger Batteriewert: "):
            messages.append(
                f"Der Batteriesensor ({detail.partition(': ')[2]}) liefert einen "
                "ungültigen Wert. Prüfe die Entität in Home Assistant."
            )
        elif detail.startswith("Gewünschte Solltemperatur "):
            messages.append(
                f"{detail}. Prüfe den eingestellten Temperaturbereich des Thermostats."
            )
        elif detail.startswith("Thermostat ") and "konnte nicht korrekt aktualisiert werden:" in detail:
            messages.append(
                "Room Heating konnte das Thermostat nicht aktualisieren. "
                f"Technischer Hinweis: {detail.partition('konnte nicht korrekt aktualisiert werden: ')[2]}"
            )
        elif "Raumtemperatur" in detail and "nicht verfügbar" in detail.lower():
            messages.append(
                "Das Thermostat liefert gerade keine gültige Raumtemperatur. "
                "Prüfe den Temperatursensor und die Thermostatverbindung."
            )
        elif "Raumtemperaturwert" in detail:
            messages.append(
                "Der gemeldete Raumtemperaturwert ist unplausibel. Prüfe den "
                "Temperatursensor des Thermostats."
            )
        else:
            messages.append(f"Heizungsdiagnose: {detail}")

    title = f"Heizungswarnung – {room_name}"
    body = f"⚠️ {title}\n\n" + "\n\n".join(f"• {message}" for message in messages)
    return title, body


def _format_degrees(value):
    """Format a temperature in German notation."""
    return f"{value:.1f}".replace(".", ",") + " °C"

async def run_notification_channels(channels, runner, on_error):
    """Run each configured notification channel independently."""
    for label, sequence in channels:
        if not sequence:
            continue
        try:
            await runner(label, sequence)
        except Exception as err:
            on_error(label, err)


def trv_temperature_source_warnings(sources):
    """Return warnings for selected TRVZB temperature-source entities."""
    warnings = []
    for source in sources:
        state = source.get("state")
        name = source.get("name") or source.get("entity_id") or "Unbekanntes TRV"
        if state in ("remote_source_offline", "local_temperature"):
            warnings.append(
                f"TRV-Temperaturquelle gestört: {name} ({state})"
            )
        elif state in ("unknown", "unavailable", None):
            warnings.append(
                f"TRV-Temperaturquellen-Status nicht verfügbar: {name}"
            )
    return warnings


def parse_room_temperature(value):
    """Return a finite room temperature or None for invalid sensor data."""
    try:
        temperature = float(value)
    except (TypeError, ValueError):
        return None
    return temperature if math.isfinite(temperature) else None


def battery_sensor_warning(entity_id, state):
    """Report a selected battery sensor that is unavailable or invalid."""
    if not entity_id:
        return None
    if state in (None, "unknown", "unavailable"):
        return f"Batteriesensor nicht verfügbar: {entity_id}"
    try:
        level = float(state)
    except (TypeError, ValueError):
        return f"Ungültiger Batteriewert: {entity_id}"
    if not math.isfinite(level) or not 0 <= level <= 100:
        return f"Ungültiger Batteriewert: {entity_id}"
    return None


def validate_school_holidays(payload, state_code):
    """Keep only well-formed holiday periods for the selected federal state."""
    if not isinstance(payload, list):
        raise ValueError("School holiday response must be a list")

    valid = []
    for holiday in payload:
        if not isinstance(holiday, dict):
            continue
        if holiday.get("bundesland") != state_code.upper():
            continue
        try:
            start = datetime.strptime(holiday["start"], "%Y-%m-%d").date()
            end = datetime.strptime(holiday["ende"], "%Y-%m-%d").date()
        except (KeyError, TypeError, ValueError):
            continue
        if end < start:
            continue
        valid.append({"start": start.isoformat(), "ende": end.isoformat()})
    if payload and not valid:
        raise ValueError("No valid school holiday periods for selected state")
    return valid



def restore_school_holiday_cache(options, selected_state):
    """Restore only validated holiday data belonging to the currently selected state.

    A malformed or timezone-naive fetch timestamp invalidates freshness, not the
    holiday dates themselves: valid dates remain usable while a refresh is forced.
    """
    state_code = options.get("_school_holidays_cache_state")
    if not selected_state or state_code != selected_state:
        return [], None, None

    try:
        holidays = validate_school_holidays(
            options.get("_school_holidays_cache", []), selected_state
        )
    except (TypeError, ValueError):
        return [], None, None

    fetched_at = options.get("_school_holidays_fetched_at")
    try:
        last_fetch = datetime.fromisoformat(fetched_at) if fetched_at else None
    except (TypeError, ValueError):
        last_fetch = None

    if last_fetch is not None and (
        last_fetch.tzinfo is None or last_fetch.utcoffset() is None
    ):
        last_fetch = None

    return holidays, last_fetch, state_code


def school_holiday_cache_payload(holidays, state_code):
    """Add the selected state marker required to validate persisted holiday data."""
    if not state_code:
        return []
    return [
        {"bundesland": state_code.upper(), **holiday}
        for holiday in holidays
        if isinstance(holiday, dict)
    ]


def school_holiday_active(holidays, current_date):
    """Return whether current_date falls within any valid inclusive holiday period."""
    for holiday in holidays:
        if not isinstance(holiday, dict):
            continue
        try:
            start = datetime.strptime(holiday["start"], "%Y-%m-%d").date()
            end = datetime.strptime(holiday["ende"], "%Y-%m-%d").date()
        except (KeyError, TypeError, ValueError):
            continue
        if start <= current_date <= end:
            return True
    return False


def thermostat_availability_diagnostic(state, heating_blocked_by=None):
    """Return a warning for an unavailable thermostat or an active heating block."""
    if state in (None, "unknown", "unavailable"):
        return "Thermostat nicht verfügbar", True
    if heating_blocked_by:
        return f"Heizung blockiert: {heating_blocked_by}", True
    return None, False


def school_holiday_refresh_due(last_fetch, now, last_error=False):
    """Return whether cached school-holiday data should be refreshed."""
    if last_fetch is None:
        return True
    if not isinstance(last_fetch, datetime) or not isinstance(now, datetime):
        return True
    if (
        last_fetch.tzinfo is None
        or last_fetch.utcoffset() is None
        or now.tzinfo is None
        or now.utcoffset() is None
    ):
        return True
    interval = timedelta(hours=6 if last_error else 24)
    try:
        return now - last_fetch >= interval
    except (TypeError, ValueError):
        return True
