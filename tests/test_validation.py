"""Tests for room heating schedule validation."""
import json
from datetime import datetime, timedelta, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import unittest

_MODULE_PATH = (
    Path(__file__).parents[1]
    / "custom_components"
    / "room_heating"
    / "validation.py"
)
_SPEC = spec_from_file_location("room_heating_validation", _MODULE_PATH)
_VALIDATION = module_from_spec(_SPEC)
_SPEC.loader.exec_module(_VALIDATION)
validate_schedule = _VALIDATION.validate_schedule
build_options_payload = _VALIDATION.build_options_payload
validate_room_name = _VALIDATION.validate_room_name
target_for_schedule = _VALIDATION.target_for_schedule
temperature_deviation_diagnostic = _VALIDATION.temperature_deviation_diagnostic
trv_temperature_source_warnings = _VALIDATION.trv_temperature_source_warnings
thermostat_availability_diagnostic = _VALIDATION.thermostat_availability_diagnostic
diagnostic_warning_started = _VALIDATION.diagnostic_warning_started
run_notification_channels = _VALIDATION.run_notification_channels
battery_sensor_warning = _VALIDATION.battery_sensor_warning
parse_room_temperature = _VALIDATION.parse_room_temperature
parse_manual_temperature = _VALIDATION.parse_manual_temperature
schedule_context = _VALIDATION.schedule_context
school_holiday_active = _VALIDATION.school_holiday_active
school_holiday_refresh_due = _VALIDATION.school_holiday_refresh_due
restore_school_holiday_cache = _VALIDATION.restore_school_holiday_cache
target_needs_update = _VALIDATION.target_needs_update
clamp_target_temperature = _VALIDATION.clamp_target_temperature
restore_deviation_state = _VALIDATION.restore_deviation_state
deviation_state_payload = _VALIDATION.deviation_state_payload
deviation_observation_needs_reset = _VALIDATION.deviation_observation_needs_reset
validate_school_holidays = _VALIDATION.validate_school_holidays
school_holiday_cache_payload = _VALIDATION.school_holiday_cache_payload






class SchoolHolidayCachePersistenceTests(unittest.TestCase):
    def test_options_updates_preserve_persisted_holiday_cache(self):
        cache = [{"bundesland": "SL", "start": "2026-12-21", "ende": "2027-01-02"}]
        current = {
            "vacation": False,
            "_school_holidays_cache": cache,
            "_school_holidays_fetched_at": "2026-12-20T12:00:00+01:00",
            "_school_holidays_cache_state": "SL",
        }
        user_input = {
            "climate_entity": "climate.living_room",
            "comfort_temperature": 21,
            "eco_temperature": 17,
            "vacation_temperature": 16,
            "school_holidays_enabled": True,
            "school_holidays_state": "SL",
        }
        payload = build_options_payload(user_input, current, {})
        self.assertEqual(payload["_school_holidays_cache"], cache)
        self.assertEqual(
            payload["_school_holidays_fetched_at"],
            current["_school_holidays_fetched_at"],
        )
        self.assertEqual(payload["_school_holidays_cache_state"], "SL")

    def test_round_trips_normalized_holidays_with_selected_state(self):
        holidays = [{"start": "2026-12-21", "ende": "2027-01-02"}]
        cached = school_holiday_cache_payload(holidays, "SL")
        self.assertEqual(
            validate_school_holidays(cached, "SL"),
            holidays,
        )

    def test_empty_state_does_not_create_cache_records(self):
        self.assertEqual(
            school_holiday_cache_payload([{"start": "2026-12-21", "ende": "2027-01-02"}], None),
            [],
        )



class DeviationStatePersistenceTests(unittest.TestCase):
    def test_round_trips_active_deviation_state(self):
        started = datetime.fromisoformat("2026-12-24T08:15:00+01:00")
        payload = deviation_state_payload(started, "warm", 18)
        self.assertEqual(
            restore_deviation_state(payload),
            (started, "warm", 18.0),
        )

    def test_rejects_incomplete_or_invalid_persisted_state(self):
        for payload in (
            {},
            {"_deviation_since": "not-a-date", "_deviation_direction": "warm", "_deviation_target": 18},
            {"_deviation_since": "2026-12-24T08:15:00", "_deviation_direction": "sideways", "_deviation_target": 18},
            {"_deviation_since": "2026-12-24T08:15:00", "_deviation_direction": "warm", "_deviation_target": 18},
            {"_deviation_since": "2026-12-24T08:15:00", "_deviation_direction": "warm", "_deviation_target": "nan"},
        ):
            with self.subTest(payload=payload):
                self.assertEqual(restore_deviation_state(payload), (None, None, None))

    def test_clear_payload_removes_timer(self):
        self.assertEqual(
            deviation_state_payload(None, None, None),
            {"_deviation_since": None, "_deviation_direction": None, "_deviation_target": None},
        )

    def test_payload_rejects_naive_timestamp(self):
        self.assertEqual(
            deviation_state_payload(datetime(2026, 12, 24, 8, 15), "warm", 18),
            {"_deviation_since": None, "_deviation_direction": None, "_deviation_target": None},
        )



class ParseManualTemperatureTests(unittest.TestCase):
    def test_accepts_numeric_values_and_strings(self):
        self.assertEqual(parse_manual_temperature(19.5), 19.5)
        self.assertEqual(parse_manual_temperature("18.5"), 18.5)

    def test_rejects_non_numeric_values(self):
        for value in (None, "warm", "unknown"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_manual_temperature(value)

    def test_rejects_non_finite_values(self):
        for value in (float("nan"), float("inf"), float("-inf"), "nan", "inf"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_manual_temperature(value)


class ClampTargetTemperatureTests(unittest.TestCase):
    def test_keeps_target_inside_supported_range(self):
        self.assertEqual(clamp_target_temperature(20, 7, 28), (20.0, False))

    def test_clamps_below_minimum(self):
        self.assertEqual(clamp_target_temperature(5, 7, 28), (7.0, True))

    def test_clamps_above_maximum(self):
        self.assertEqual(clamp_target_temperature(30, 7, 28), (28.0, True))

    def test_accepts_numeric_string_limits(self):
        self.assertEqual(clamp_target_temperature(5, "7", "28"), (7.0, True))

    def test_ignores_missing_or_invalid_limits(self):
        self.assertEqual(clamp_target_temperature(5, None, 28), (5.0, False))
        self.assertEqual(clamp_target_temperature(5, "bad", 28), (5.0, False))
        self.assertEqual(clamp_target_temperature(5, 28, 7), (5.0, False))

    def test_applies_available_limit_when_other_limit_is_missing(self):
        self.assertEqual(clamp_target_temperature(5, 7, None), (7.0, True))
        self.assertEqual(clamp_target_temperature(30, None, 28), (28.0, True))

    def test_rejects_non_finite_requested_target(self):
        for value in (float("nan"), float("inf")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    clamp_target_temperature(value, 7, 28)


class TargetNeedsUpdateTests(unittest.TestCase):
    def test_sends_initial_target_when_climate_has_no_valid_target(self):
        self.assertTrue(target_needs_update(None, None, 20))

    def test_skips_startup_command_when_climate_already_matches_schedule(self):
        self.assertFalse(target_needs_update(None, 20, 20))
        self.assertFalse(target_needs_update(None, "20.05", 20))

    def test_sends_startup_command_when_climate_target_differs(self):
        self.assertTrue(target_needs_update(None, 18, 20))

    def test_skips_when_current_and_last_targets_match(self):
        self.assertFalse(target_needs_update(20, 20.05, 20))

    def test_updates_when_target_changes(self):
        self.assertTrue(target_needs_update(19, 20, 20))

    def test_updates_when_thermostat_target_differs(self):
        self.assertTrue(target_needs_update(20, 18, 20))

    def test_accepts_numeric_string_from_climate_attributes(self):
        self.assertFalse(target_needs_update(20, "20.0", 20))

    def test_updates_for_missing_or_invalid_values(self):
        for value in (None, "unknown", "unavailable", float("nan"), float("inf")):
            with self.subTest(value=value):
                self.assertTrue(target_needs_update(20, value, 20))


class ValidateRoomNameTests(unittest.TestCase):
    def test_trims_whitespace(self):
        self.assertEqual(validate_room_name("  Esszimmer  "), "Esszimmer")

    def test_rejects_blank_name(self):
        with self.assertRaises(ValueError):
            validate_room_name("   ")

    def test_rejects_non_text_name(self):
        with self.assertRaises(ValueError):
            validate_room_name(None)

    def test_rejects_name_longer_than_64_characters(self):
        with self.assertRaises(ValueError):
            validate_room_name("R" * 65)


class OptionsPayloadTests(unittest.TestCase):
    def setUp(self):
        self.current = {"vacation": True}

    def test_clears_omitted_optional_entities_and_actions(self):
        payload = build_options_payload(
            {"climate_entity": "climate.living_room", "comfort_temperature": "21",
             "eco_temperature": "17", "vacation_temperature": "16"},
            self.current, {"0": []},
        )
        self.assertIsNone(payload["battery_entity"])
        self.assertEqual(payload["trv_temperature_sensor_selectors"], [])
        self.assertEqual(payload["notify_ha_action"], [])
        self.assertEqual(payload["notify_mobile_action"], [])
        self.assertEqual(payload["notify_alexa_action"], [])

    def test_preserves_vacation_and_normalizes_temperatures(self):
        payload = build_options_payload(
            {"climate_entity": "climate.living_room", "comfort_temperature": "22.5",
             "eco_temperature": "17.5", "vacation_temperature": "15.5"},
            self.current, {"0": []},
        )
        self.assertTrue(payload["vacation"])
        self.assertEqual(payload["comfort_temperature"], 22.5)
        self.assertEqual(payload["eco_temperature"], 17.5)
        self.assertEqual(payload["vacation_temperature"], 15.5)

    def test_disabling_school_holidays_clears_selected_state(self):
        payload = build_options_payload(
            {"climate_entity": "climate.living_room", "comfort_temperature": 21,
             "eco_temperature": 17, "vacation_temperature": 16,
             "school_holidays_enabled": False, "school_holidays_state": "SL"},
            {}, {"0": []},
        )
        self.assertFalse(payload["school_holidays_enabled"])
        self.assertIsNone(payload["school_holidays_state"])

    def test_enabled_school_holidays_keep_selected_state(self):
        payload = build_options_payload(
            {"climate_entity": "climate.living_room", "comfort_temperature": 21,
             "eco_temperature": 17, "vacation_temperature": 16,
             "school_holidays_enabled": True, "school_holidays_state": "BY"},
            {}, {"0": []},
        )
        self.assertTrue(payload["school_holidays_enabled"])
        self.assertEqual(payload["school_holidays_state"], "BY")

    def test_options_payload_stores_holiday_plan_separately(self):
        regular = {"0": [{"start": "06:00", "end": "08:00", "temperature": 21}]}
        holidays = {"0": [{"start": "09:00", "end": "11:00", "temperature": 19}]}
        alexa_action = [{"action": "notify.alexa_media"}]
        payload = build_options_payload(
            {"climate_entity": "climate.living_room", "comfort_temperature": 21,
             "eco_temperature": 17, "vacation_temperature": 16},
            {"schedule": regular, "holiday_schedule": holidays,
             "notify_alexa_action": alexa_action}, regular,
        )

        self.assertEqual(payload["schedule"], regular)
        self.assertEqual(payload["holiday_schedule"], holidays)
        self.assertEqual(payload["notify_alexa_action"], alexa_action)


class ValidateScheduleTests(unittest.TestCase):
    def test_normalizes_all_weekdays(self):
        schedule = validate_schedule({"0": [
            {"start": "06:00", "end": "08:00", "temperature": "20.5"},
        ]})

        self.assertEqual(schedule["0"], [
            {"start": "06:00", "end": "08:00", "temperature": 20.5, "enabled": True},
        ])
        self.assertTrue(all(schedule[day] == [] for day in map(str, range(1, 7))))

    def test_accepts_json_and_touching_periods(self):
        schedule = {"1": [
            {"start": "06:00", "end": "08:00", "temperature": 20},
            {"start": "08:00", "end": "09:00", "temperature": 19},
        ]}

        self.assertEqual(len(validate_schedule(json.dumps(schedule))["1"]), 2)

    def test_preserves_disabled_period(self):
        schedule = validate_schedule({"0": [
            {"start": "06:00", "end": "08:00", "temperature": 20, "enabled": False},
        ]})
        self.assertFalse(schedule["0"][0]["enabled"])

    def test_rejects_non_boolean_enabled_flag(self):
        with self.assertRaises(ValueError):
            validate_schedule({"0": [
                {"start": "06:00", "end": "08:00", "temperature": 20, "enabled": "false"},
            ]})

    def test_resolves_only_enabled_periods(self):
        now = datetime(2026, 10, 12, 7, 0)
        schedule = validate_schedule({"0": [
            {"start": "06:00", "end": "08:00", "temperature": 21, "enabled": False},
        ]})
        self.assertEqual(target_for_schedule(schedule, now, 17), (17.0, "eco"))

        schedule["0"][0]["enabled"] = True
        self.assertEqual(target_for_schedule(schedule, now, 17), (21.0, "comfort"))

    def test_vacation_temperature_takes_precedence(self):
        now = datetime(2026, 10, 12, 7, 0)
        schedule = validate_schedule({"0": [
            {"start": "06:00", "end": "08:00", "temperature": 21},
        ]})
        self.assertEqual(
            target_for_schedule(schedule, now, 17, vacation=True, vacation_temperature=16),
            (16.0, "vacation"),
        )

    def test_rejects_invalid_input(self):
        schedules = [
            {"7": []},
            {"0": "not a list"},
            {"0": [{"start": "6:00", "end": "08:00", "temperature": 20}]},
            {"0": [{"start": "06:00", "end": "08:00", "temperature": 31}]},
            {"0": [
                {"start": "06:00", "end": "08:00", "temperature": 20},
                {"start": "07:30", "end": "09:00", "temperature": 19},
            ]},
        ]
        for schedule in schedules:
            with self.subTest(schedule=schedule):
                with self.assertRaises((ValueError, TypeError, KeyError)):
                    validate_schedule(schedule)

    def test_rejects_invalid_json(self):
        with self.assertRaises(json.JSONDecodeError):
            validate_schedule("{")



class ScheduleContextTests(unittest.TestCase):
    def setUp(self):
        self.schedule = validate_schedule({"0": [
            {"start": "06:00", "end": "08:00", "temperature": 21},
            {"start": "17:00", "end": "22:00", "temperature": 20},
        ]})

    def test_manual_override_context_changes_at_comfort_and_eco_boundaries(self):
        before_first = schedule_context(self.schedule, datetime(2026, 10, 12, 5, 59), 17)
        morning = schedule_context(self.schedule, datetime(2026, 10, 12, 6, 0), 17)
        between = schedule_context(self.schedule, datetime(2026, 10, 12, 8, 0), 17)
        evening = schedule_context(self.schedule, datetime(2026, 10, 12, 17, 0), 17)
        after_evening = schedule_context(self.schedule, datetime(2026, 10, 12, 22, 0), 17)

        self.assertNotEqual(before_first, morning)
        self.assertNotEqual(morning, between)
        self.assertNotEqual(between, evening)
        self.assertNotEqual(evening, after_evening)

    def test_eco_context_changes_on_new_weekday(self):
        monday = schedule_context(self.schedule, datetime(2026, 10, 12, 12, 0), 17)
        tuesday = schedule_context(self.schedule, datetime(2026, 10, 13, 12, 0), 17)
        self.assertNotEqual(monday, tuesday)

    def test_vacation_context_is_stable(self):
        first = schedule_context(self.schedule, datetime(2026, 10, 12, 12, 0), 17, True, 16)
        later = schedule_context(self.schedule, datetime(2026, 10, 13, 20, 0), 17, True, 16)
        self.assertEqual(first, later)


class TemperatureDeviationDiagnosticTests(unittest.TestCase):
    def test_no_warning_below_threshold(self):
        self.assertEqual(
            temperature_deviation_diagnostic(1.4, 60),
            ("Keine Auffälligkeit", False),
        )

    def test_observes_warm_room_before_timeout(self):
        message, warning = temperature_deviation_diagnostic(2.0, 14.9)
        self.assertIn("beobachtet", message)
        self.assertFalse(warning)

    def test_warns_when_room_is_too_warm(self):
        message, warning = temperature_deviation_diagnostic(2.0, 15, trend_delta=0.2)
        self.assertIn("zu warm", message)
        self.assertTrue(warning)

    def test_warns_when_room_is_too_cold(self):
        message, warning = temperature_deviation_diagnostic(-2.0, 15)
        self.assertIn("nicht erreicht", message)
        self.assertTrue(warning)

    def test_exact_threshold_is_observed(self):
        message, warning = temperature_deviation_diagnostic(-1.5, 0)
        self.assertIn("beobachtet", message)
        self.assertFalse(warning)



class TrvTemperatureSourceDiagnosticTests(unittest.TestCase):
    def test_remote_temperature_is_healthy(self):
        self.assertEqual(
            trv_temperature_source_warnings([
                {"entity_id": "select.trv", "name": "TRV Küche", "state": "remote_temperature"},
            ]),
            [],
        )

    def test_internal_sensor_fallback_warns(self):
        warnings = trv_temperature_source_warnings([
            {"entity_id": "select.trv", "name": "TRV Küche", "state": "local_temperature"},
        ])
        self.assertEqual(len(warnings), 1)
        self.assertIn("TRV Küche", warnings[0])
        self.assertIn("local_temperature", warnings[0])

    def test_external_source_offline_warns(self):
        warnings = trv_temperature_source_warnings([
            {"entity_id": "select.trv", "name": "TRV Esszimmer", "state": "remote_source_offline"},
        ])
        self.assertEqual(len(warnings), 1)
        self.assertIn("remote_source_offline", warnings[0])

    def test_unavailable_selector_warns(self):
        warnings = trv_temperature_source_warnings([
            {"entity_id": "select.trv", "name": "TRV Wohnzimmer", "state": "unavailable"},
        ])
        self.assertEqual(len(warnings), 1)
        self.assertIn("nicht verfügbar", warnings[0])

    def test_multiple_trvs_only_report_the_affected_devices(self):
        warnings = trv_temperature_source_warnings([
            {"entity_id": "select.kueche", "name": "TRV Küche", "state": "remote_temperature"},
            {"entity_id": "select.esszimmer", "name": "TRV Esszimmer", "state": "remote_source_offline"},
            {"entity_id": "select.wohnzimmer", "name": "TRV Wohnzimmer", "state": "remote_temperature"},
        ])
        self.assertEqual(len(warnings), 1)
        self.assertIn("TRV Esszimmer", warnings[0])



class DiagnosticNotificationEdgeTests(unittest.TestCase):
    def test_notifies_when_warning_starts(self):
        self.assertTrue(diagnostic_warning_started(False, True))

    def test_does_not_repeat_while_warning_remains_active(self):
        self.assertFalse(diagnostic_warning_started(True, True))

    def test_recovery_resets_notification_edge_for_next_warning(self):
        warning_active = False
        notifications = []
        for warning in (True, True, True, False, False, True):
            notifications.append(diagnostic_warning_started(warning_active, warning))
            warning_active = warning
        self.assertEqual(notifications, [True, False, False, False, False, True])

    def test_distinct_warning_while_another_warning_remains_active_does_not_spam(self):
        # The coordinator intentionally notifies on the aggregate warning edge,
        # not on every message change while any warning remains active.
        self.assertFalse(diagnostic_warning_started(True, True))

    def test_does_not_notify_when_no_warning_is_active(self):
        self.assertFalse(diagnostic_warning_started(False, False))
        self.assertFalse(diagnostic_warning_started(True, False))


class NotificationChannelIsolationTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_failed_channel_does_not_prevent_later_channels(self):
        attempted = []
        errors = []

        async def runner(label, sequence):
            attempted.append(label)
            if label == "mobile":
                raise RuntimeError("push service unavailable")

        def on_error(label, error):
            errors.append((label, str(error)))

        await run_notification_channels(
            [
                ("Home Assistant", ["ha_action"]),
                ("mobile", ["mobile_action"]),
                ("Alexa", ["alexa_action"]),
            ],
            runner,
            on_error,
        )

        self.assertEqual(attempted, ["Home Assistant", "mobile", "Alexa"])
        self.assertEqual(errors, [("mobile", "push service unavailable")])

    async def test_empty_channel_is_skipped(self):
        attempted = []

        async def runner(label, sequence):
            attempted.append(label)

        await run_notification_channels(
            [("Home Assistant", []), ("Alexa", ["announce"])],
            runner,
            lambda label, error: self.fail("unexpected notification error"),
        )

        self.assertEqual(attempted, ["Alexa"])



class RoomTemperatureParsingTests(unittest.TestCase):
    def test_parses_finite_numeric_values(self):
        self.assertEqual(parse_room_temperature("19.5"), 19.5)

    def test_rejects_missing_invalid_and_non_finite_values(self):
        for value in (None, "unknown", "unavailable", "nan", "inf", "-inf"):
            with self.subTest(value=value):
                self.assertIsNone(parse_room_temperature(value))


class BatterySensorDiagnosticTests(unittest.TestCase):
    def test_unconfigured_battery_sensor_is_ignored(self):
        self.assertIsNone(battery_sensor_warning(None, None))

    def test_unavailable_selected_sensor_warns(self):
        self.assertIn("nicht verfügbar", battery_sensor_warning("sensor.trv_battery", "unavailable"))

    def test_invalid_battery_value_warns(self):
        self.assertIn("Ungültiger", battery_sensor_warning("sensor.trv_battery", "unknownish"))
        self.assertIn("Ungültiger", battery_sensor_warning("sensor.trv_battery", "140"))
        self.assertIn("Ungültiger", battery_sensor_warning("sensor.trv_battery", "nan"))
        self.assertIn("Ungültiger", battery_sensor_warning("sensor.trv_battery", "inf"))

    def test_valid_battery_value_has_no_sensor_warning(self):
        self.assertIsNone(battery_sensor_warning("sensor.trv_battery", "55"))


class ThermostatAvailabilityDiagnosticTests(unittest.TestCase):
    def test_unavailable_thermostat_warns(self):
        self.assertEqual(
            thermostat_availability_diagnostic("unavailable"),
            ("Thermostat nicht verfügbar", True),
        )

    def test_missing_thermostat_warns(self):
        self.assertEqual(
            thermostat_availability_diagnostic(None),
            ("Thermostat nicht verfügbar", True),
        )

    def test_heating_block_warns(self):
        message, warning = thermostat_availability_diagnostic("heat", "window")
        self.assertIn("Heizung blockiert", message)
        self.assertTrue(warning)

    def test_healthy_thermostat_has_no_block_warning(self):
        self.assertEqual(thermostat_availability_diagnostic("heat"), (None, False))



class SchoolHolidayTests(unittest.TestCase):
    def test_inclusive_start_and_end_dates_are_active(self):
        holidays = [{"start": "2027-07-01", "ende": "2027-07-10"}]
        self.assertTrue(school_holiday_active(holidays, datetime(2027, 7, 1).date()))
        self.assertTrue(school_holiday_active(holidays, datetime(2027, 7, 10).date()))

    def test_date_outside_holiday_is_inactive(self):
        holidays = [{"start": "2027-07-01", "ende": "2027-07-10"}]
        self.assertFalse(school_holiday_active(holidays, datetime(2027, 7, 11).date()))

    def test_multiple_periods_and_invalid_records(self):
        holidays = [
            {"start": "invalid", "ende": "2027-01-02"},
            {"start": "2027-04-01", "ende": "2027-04-10"},
            {"start": "2027-12-20", "ende": "2028-01-05"},
        ]
        self.assertTrue(school_holiday_active(holidays, datetime(2027, 12, 31).date()))
        self.assertFalse(school_holiday_active(holidays, datetime(2027, 6, 1).date()))



class ValidateSchoolHolidayPayloadTests(unittest.TestCase):
    def test_keeps_only_valid_periods_for_selected_state(self):
        payload = [
            {"bundesland": "SL", "start": "2027-07-01", "ende": "2027-07-10"},
            {"bundesland": "BY", "start": "2027-08-01", "ende": "2027-08-10"},
            {"bundesland": "SL", "start": "bad-date", "ende": "2027-07-10"},
            {"bundesland": "SL", "start": "2027-07-10", "ende": "2027-07-01"},
        ]
        self.assertEqual(
            validate_school_holidays(payload, "SL"),
            [{"start": "2027-07-01", "ende": "2027-07-10"}],
        )

    def test_rejects_non_list_response(self):
        with self.assertRaises(ValueError):
            validate_school_holidays({"error": "bad response"}, "SL")

    def test_rejects_nonempty_response_without_valid_state_records(self):
        with self.assertRaises(ValueError):
            validate_school_holidays(
                [{"bundesland": "BY", "start": "2027-07-01", "ende": "2027-07-10"}],
                "SL",
            )

    def test_empty_year_data_is_allowed(self):
        self.assertEqual(validate_school_holidays([], "SL"), [])


class SchoolHolidayRefreshTimingTests(unittest.TestCase):
    def test_refreshes_immediately_without_cached_fetch(self):
        now = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
        self.assertTrue(school_holiday_refresh_due(None, now))

    def test_successful_fetch_is_cached_for_24_hours(self):
        fetched = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
        self.assertFalse(school_holiday_refresh_due(fetched, fetched + timedelta(hours=23, minutes=59)))
        self.assertTrue(school_holiday_refresh_due(fetched, fetched + timedelta(hours=24)))

    def test_failed_fetch_retries_after_six_hours(self):
        fetched = datetime(2026, 12, 23, 6, 0, tzinfo=timezone.utc)
        self.assertFalse(school_holiday_refresh_due(fetched, fetched + timedelta(hours=5, minutes=59), last_error=True))
        self.assertTrue(school_holiday_refresh_due(fetched, fetched + timedelta(hours=6), last_error=True))

    def test_error_free_refresh_uses_normal_interval(self):
        fetched = datetime(2026, 12, 22, 6, 0, tzinfo=timezone.utc)
        self.assertFalse(school_holiday_refresh_due(fetched, fetched + timedelta(hours=6), last_error=False))

    def test_naive_cached_timestamp_forces_refresh(self):
        fetched = datetime(2026, 12, 22, 6, 0)
        now = datetime(2026, 12, 23, 6, 0, tzinfo=timezone.utc)
        self.assertTrue(school_holiday_refresh_due(fetched, now))

    def test_naive_current_timestamp_forces_refresh(self):
        fetched = datetime(2026, 12, 22, 6, 0, tzinfo=timezone.utc)
        now = datetime(2026, 12, 23, 6, 0)
        self.assertTrue(school_holiday_refresh_due(fetched, now))


class RestoreSchoolHolidayCacheTests(unittest.TestCase):
    def setUp(self):
        self.fetched_at = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
        self.options = {
            "school_holidays_state": "SL",
            "_school_holidays_cache_state": "SL",
            "_school_holidays_cache": [
                {"bundesland": "SL", "start": "2027-07-01", "ende": "2027-07-10"},
            ],
            "_school_holidays_fetched_at": self.fetched_at.isoformat(),
        }

    def test_restores_valid_cache_for_selected_state(self):
        holidays, fetched_at, state_code = restore_school_holiday_cache(self.options, "SL")
        self.assertEqual(holidays, [{"start": "2027-07-01", "ende": "2027-07-10"}])
        self.assertEqual(fetched_at, self.fetched_at)
        self.assertEqual(state_code, "SL")

    def test_does_not_restore_cache_from_another_state(self):
        holidays, fetched_at, state_code = restore_school_holiday_cache(self.options, "BY")
        self.assertEqual(holidays, [])
        self.assertIsNone(fetched_at)
        self.assertIsNone(state_code)

    def test_naive_timestamp_keeps_valid_dates_but_forces_refresh(self):
        options = {
            **self.options,
            "_school_holidays_fetched_at": "2026-12-23T12:00:00",
        }
        holidays, fetched_at, state_code = restore_school_holiday_cache(options, "SL")
        self.assertEqual(len(holidays), 1)
        self.assertIsNone(fetched_at)
        self.assertEqual(state_code, "SL")

    def test_malformed_timestamp_keeps_valid_dates_but_forces_refresh(self):
        options = {**self.options, "_school_holidays_fetched_at": "not-a-date"}
        holidays, fetched_at, state_code = restore_school_holiday_cache(options, "SL")
        self.assertEqual(len(holidays), 1)
        self.assertIsNone(fetched_at)
        self.assertEqual(state_code, "SL")

    def test_malformed_holiday_cache_is_rejected(self):
        options = {**self.options, "_school_holidays_cache": [{"bundesland": "SL", "start": "bad", "ende": "2027-07-10"}]}
        holidays, fetched_at, state_code = restore_school_holiday_cache(options, "SL")
        self.assertEqual(holidays, [])
        self.assertIsNone(fetched_at)
        self.assertIsNone(state_code)

    def test_disabled_or_unselected_state_does_not_restore_cache(self):
        holidays, fetched_at, state_code = restore_school_holiday_cache(self.options, None)
        self.assertEqual(holidays, [])
        self.assertIsNone(fetched_at)
        self.assertIsNone(state_code)


class VacationModeTransitionTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 23, 12, 0)
        self.schedule = validate_schedule({"2": [
            {"start": "06:00", "end": "22:00", "temperature": 21},
        ]})

    def test_automatic_school_holiday_uses_separate_schedule(self):
        holiday_schedule = validate_schedule({"2": [
            {"start": "06:00", "end": "22:00", "temperature": 18},
        ]})
        self.assertEqual(
            target_for_schedule(self.schedule, self.now, 17, False, 16, True, holiday_schedule),
            (18.0, "holiday_comfort"),
        )

    def test_automatic_school_holiday_end_resumes_weekly_schedule(self):
        holiday_schedule = validate_schedule({"2": [
            {"start": "06:00", "end": "22:00", "temperature": 18},
        ]})
        self.assertEqual(
            target_for_schedule(self.schedule, self.now, 17, False, 16, True, holiday_schedule),
            (18.0, "holiday_comfort"),
        )
        self.assertEqual(
            target_for_schedule(self.schedule, self.now, 17, False, 16, False, holiday_schedule),
            (21.0, "comfort"),
        )

    def test_manual_vacation_overrides_automatic_holiday_schedule(self):
        holiday_schedule = validate_schedule({"2": [
            {"start": "06:00", "end": "22:00", "temperature": 18},
        ]})
        self.assertEqual(
            target_for_schedule(self.schedule, self.now, 17, True, 16, True, holiday_schedule),
            (16.0, "vacation"),
        )

    def test_holiday_schedule_context_is_distinct_from_regular_schedule(self):
        holiday_schedule = validate_schedule({"2": [
            {"start": "06:00", "end": "22:00", "temperature": 18},
        ]})
        self.assertEqual(
            schedule_context(self.schedule, self.now, 17, False, 16, True, holiday_schedule)[0],
            "holiday_comfort",
        )
        self.assertEqual(schedule_context(self.schedule, self.now, 17)[0], "comfort")


class ManualOverrideScheduleContextTests(unittest.TestCase):
    def setUp(self):
        self.schedule = validate_schedule({"2": [
            {"start": "06:00", "end": "08:00", "temperature": 20},
            {"start": "17:00", "end": "22:00", "temperature": 21},
        ]})

    def test_override_context_stays_stable_inside_same_comfort_slot(self):
        first = datetime(2026, 12, 23, 18, 0)
        later = datetime(2026, 12, 23, 20, 30)
        self.assertEqual(
            schedule_context(self.schedule, first, 17),
            schedule_context(self.schedule, later, 17),
        )

    def test_override_context_changes_at_comfort_slot_end(self):
        during = datetime(2026, 12, 23, 21, 59)
        after = datetime(2026, 12, 23, 22, 0)
        self.assertNotEqual(
            schedule_context(self.schedule, during, 17),
            schedule_context(self.schedule, after, 17),
        )

    def test_separate_eco_intervals_have_distinct_contexts(self):
        before_first = datetime(2026, 12, 23, 5, 59)
        between_slots = datetime(2026, 12, 23, 8, 0)
        self.assertNotEqual(
            schedule_context(self.schedule, before_first, 17),
            schedule_context(self.schedule, between_slots, 17),
        )

    def test_override_context_changes_on_new_weekday(self):
        wednesday = datetime(2026, 12, 23, 22, 0)
        thursday = datetime(2026, 12, 24, 0, 0)
        self.assertNotEqual(
            schedule_context(self.schedule, wednesday, 17),
            schedule_context(self.schedule, thursday, 17),
        )


class DeviationObservationResetTests(unittest.TestCase):
    def test_initial_observation_starts_timer(self):
        self.assertTrue(deviation_observation_needs_reset(None, None, None, "warm", 20))

    def test_direction_change_restarts_timer(self):
        self.assertTrue(deviation_observation_needs_reset(
            datetime(2026, 12, 24, 10, 0), "warm", 20, "cold", 20
        ))

    def test_target_change_of_point_one_degree_restarts_timer(self):
        self.assertTrue(deviation_observation_needs_reset(
            datetime(2026, 12, 24, 10, 0), "warm", 20, "warm", 20.1
        ))

    def test_same_target_keeps_observation_timer(self):
        self.assertFalse(deviation_observation_needs_reset(
            datetime(2026, 12, 24, 10, 0), "warm", 20, "warm", 20
        ))

    def test_small_float_noise_does_not_restart_timer(self):
        self.assertFalse(deviation_observation_needs_reset(
            datetime(2026, 12, 24, 10, 0), "warm", 20, "warm", 20.05
        ))

    def test_invalid_previous_target_restarts_timer(self):
        self.assertTrue(deviation_observation_needs_reset(
            datetime(2026, 12, 24, 10, 0), "warm", "nan", "warm", 20
        ))



class ScheduleDayBoundaryTests(unittest.TestCase):
    def test_midnight_switches_to_the_next_weekday_schedule(self):
        schedule = validate_schedule({
            "6": [{"start": "22:00", "end": "23:59", "temperature": 20}],
            "0": [{"start": "00:00", "end": "06:00", "temperature": 21}],
        })
        sunday_late = datetime(2026, 10, 11, 23, 30)
        monday_early = datetime(2026, 10, 12, 0, 0)

        self.assertEqual(
            target_for_schedule(schedule, sunday_late, 17),
            (20.0, "comfort"),
        )
        self.assertEqual(
            target_for_schedule(schedule, monday_early, 17),
            (21.0, "comfort"),
        )
        self.assertNotEqual(
            schedule_context(schedule, sunday_late, 17),
            schedule_context(schedule, monday_early, 17),
        )

    def test_disabled_period_does_not_override_eco_temperature(self):
        schedule = validate_schedule({
            "0": [{"start": "06:00", "end": "08:00", "temperature": 21, "enabled": False}],
        })
        now = datetime(2026, 10, 12, 7, 0)

        self.assertEqual(target_for_schedule(schedule, now, 17), (17.0, "eco"))
        self.assertEqual(
            schedule_context(schedule, now, 17),
            schedule_context(schedule, now, 17),
        )

    def test_empty_day_uses_eco_and_new_day_has_a_distinct_context(self):
        schedule = validate_schedule({"0": [], "1": []})
        monday = datetime(2026, 10, 12, 23, 59)
        tuesday = datetime(2026, 10, 13, 0, 0)

        self.assertEqual(target_for_schedule(schedule, monday, 17), (17.0, "eco"))
        self.assertEqual(target_for_schedule(schedule, tuesday, 17), (17.0, "eco"))
        self.assertNotEqual(
            schedule_context(schedule, monday, 17),
            schedule_context(schedule, tuesday, 17),
        )



class DaylightSavingTimeScheduleTests(unittest.TestCase):
    def test_repeated_autumn_hour_keeps_the_same_schedule_slot(self):
        from zoneinfo import ZoneInfo

        berlin = ZoneInfo("Europe/Berlin")
        schedule = validate_schedule({
            "6": [{"start": "02:00", "end": "03:00", "temperature": 20}],
        })
        first_0230 = datetime(2026, 10, 25, 2, 30, tzinfo=berlin, fold=0)
        second_0230 = datetime(2026, 10, 25, 2, 30, tzinfo=berlin, fold=1)

        self.assertNotEqual(first_0230.utcoffset(), second_0230.utcoffset())
        self.assertEqual(
            target_for_schedule(schedule, first_0230, 17),
            (20.0, "comfort"),
        )
        self.assertEqual(
            target_for_schedule(schedule, second_0230, 17),
            (20.0, "comfort"),
        )
        self.assertEqual(
            schedule_context(schedule, first_0230, 17),
            schedule_context(schedule, second_0230, 17),
        )

    def test_spring_forward_skips_nonexistent_local_schedule_time(self):
        from zoneinfo import ZoneInfo

        berlin = ZoneInfo("Europe/Berlin")
        schedule = validate_schedule({
            "6": [{"start": "02:00", "end": "03:00", "temperature": 20}],
        })
        before_jump = datetime(2026, 3, 29, 1, 59, tzinfo=berlin)
        after_jump = datetime(2026, 3, 29, 3, 0, tzinfo=berlin)

        self.assertEqual(target_for_schedule(schedule, before_jump, 17), (17.0, "eco"))
        # The 02:00–03:00 local interval does not occur on the spring DST date.
        self.assertEqual(target_for_schedule(schedule, after_jump, 17), (17.0, "eco"))



class OptionsUpdatePreservationTests(unittest.TestCase):
    def test_editing_one_room_preserves_its_independent_settings_and_cache(self):
        current = {
            "vacation": True,
            "_deviation_since": "2026-12-24T08:15:00+01:00",
            "_deviation_direction": "warm",
            "_deviation_target": 18.0,
            "_school_holidays_cache": [{"start": "2026-12-20", "ende": "2026-12-28"}],
            "_school_holidays_fetched_at": "2026-12-19T12:00:00+01:00",
            "_school_holidays_cache_state": "SL",
        }
        user_input = {
            "climate_entity": "climate.living_room",
            "comfort_temperature": 22,
            "eco_temperature": 17,
            "vacation_temperature": 15,
            "school_holidays_enabled": True,
            "school_holidays_state": "SL",
        }
        schedule = validate_schedule({"0": [
            {"start": "06:00", "end": "08:00", "temperature": 22},
        ]})

        payload = build_options_payload(user_input, current, schedule)

        self.assertTrue(payload["vacation"])
        self.assertEqual(payload["_deviation_since"], current["_deviation_since"])
        self.assertEqual(payload["_deviation_direction"], "warm")
        self.assertEqual(payload["_deviation_target"], 18.0)
        self.assertEqual(payload["_school_holidays_cache"], current["_school_holidays_cache"])
        self.assertEqual(payload["_school_holidays_fetched_at"], current["_school_holidays_fetched_at"])
        self.assertEqual(payload["_school_holidays_cache_state"], "SL")
        self.assertEqual(payload["schedule"]["0"][0]["temperature"], 22.0)

    def test_disabling_school_holidays_clears_state_but_preserves_manual_vacation(self):
        current = {
            "vacation": True,
            "_school_holidays_cache": [{"start": "2026-12-20", "ende": "2026-12-28"}],
            "_school_holidays_fetched_at": "2026-12-19T12:00:00+01:00",
            "_school_holidays_cache_state": "SL",
        }
        user_input = {
            "climate_entity": "climate.bedroom",
            "comfort_temperature": 21,
            "eco_temperature": 17,
            "vacation_temperature": 16,
            "school_holidays_enabled": False,
            "school_holidays_state": "SL",
        }

        payload = build_options_payload(user_input, current, validate_schedule({}))

        self.assertTrue(payload["vacation"])
        self.assertFalse(payload["school_holidays_enabled"])
        self.assertIsNone(payload["school_holidays_state"])
        # The coordinator clears stale cache data on its next refresh when disabled.
        self.assertEqual(payload["_school_holidays_cache"], current["_school_holidays_cache"])

    def test_room_option_payloads_do_not_share_mutable_schedule_or_cache(self):
        first_room = build_options_payload(
            {
                "climate_entity": "climate.kitchen",
                "comfort_temperature": 21,
                "eco_temperature": 17,
                "vacation_temperature": 16,
                "school_holidays_enabled": True,
                "school_holidays_state": "SL",
            },
            {},
            validate_schedule({"0": [{"start": "06:00", "end": "08:00", "temperature": 21}]}),
        )
        second_room = build_options_payload(
            {
                "climate_entity": "climate.office",
                "comfort_temperature": 23,
                "eco_temperature": 18,
                "vacation_temperature": 15,
                "school_holidays_enabled": True,
                "school_holidays_state": "BY",
            },
            {},
            validate_schedule({"0": [{"start": "08:00", "end": "09:00", "temperature": 23}]}),
        )

        first_room["schedule"]["0"][0]["temperature"] = 19
        first_room["_school_holidays_cache"].append(
            {"start": "2027-01-01", "ende": "2027-01-02"}
        )

        self.assertEqual(second_room["schedule"]["0"][0]["temperature"], 23.0)
        self.assertEqual(second_room["_school_holidays_cache"], [])
        self.assertEqual(first_room["school_holidays_state"], "SL")
        self.assertEqual(second_room["school_holidays_state"], "BY")

