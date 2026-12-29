"""Runtime tests for the Room Heating coordinator with Home Assistant fixtures."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from custom_components.room_heating.coordinator import RoomHeatingCoordinator


def make_entry(options=None):
    """Build the minimal config-entry shape used by the coordinator."""
    base_options = {
        "climate_entity": "climate.test_room",
        "eco_temperature": 17,
        "comfort_temperature": 21,
        "vacation_temperature": 16,
        "vacation": False,
        "school_holidays_enabled": False,
        "_school_holidays_cache": [],
        "_school_holidays_fetched_at": None,
        "_school_holidays_cache_state": None,
        "_deviation_since": None,
        "_deviation_direction": None,
        "_deviation_target": None,
    }
    base_options.update(options or {})
    return SimpleNamespace(
        entry_id="test_room",
        title="Test room",
        data={"room_name": "Test room", "climate_entity": "climate.test_room"},
        options=base_options,
    )


def test_automatic_holiday_uses_room_holiday_schedule(hass):
    entry = make_entry({
        "schedule": {"2": [{"start": "06:00", "end": "22:00", "temperature": 21}]},
        "holiday_schedule": {"2": [{"start": "09:00", "end": "12:00", "temperature": 19}]},
    })
    coordinator = RoomHeatingCoordinator(hass, entry)
    coordinator._school_holidays_active = True

    target, status = coordinator.target_temperature(datetime(2026, 12, 23, 10, 0))

    assert (target, status) == (19.0, "holiday_comfort")


def test_manual_vacation_still_uses_vacation_temperature_during_school_holidays(hass):
    entry = make_entry({
        "vacation": True,
        "holiday_schedule": {"2": [{"start": "09:00", "end": "12:00", "temperature": 19}]},
    })
    coordinator = RoomHeatingCoordinator(hass, entry)
    coordinator._school_holidays_active = True

    target, status = coordinator.target_temperature(datetime(2026, 12, 23, 10, 0))

    assert (target, status) == (16.0, "vacation")


@pytest.mark.asyncio
async def test_unavailable_thermostat_sets_unavailable_status(hass):
    """An unavailable source thermostat is reported without calling its service."""
    coordinator = RoomHeatingCoordinator(hass, make_entry())
    start = datetime(2026, 12, 24, 12, 0)
    await coordinator.async_update(now=start)

    assert coordinator.status == "unavailable"
    assert coordinator.data["status"] == "unavailable"
    assert coordinator.data["diagnostic_warning"] is False
    assert "Anlaufzeit" in coordinator.data["diagnostic"]

    await coordinator.async_update(now=start + timedelta(minutes=5))
    assert "nicht verfügbar" in coordinator.data["diagnostic"].lower()
    assert coordinator.data["diagnostic_warning"] is True


@pytest.mark.asyncio
async def test_failed_set_temperature_is_retried_on_next_update(hass):
    """A failed climate service call must not mark the target as applied."""
    hass.states.async_set(
        "climate.test_room",
        "heat",
        {
            "temperature": 16,
            "current_temperature": 17,
            "min_temp": 5,
            "max_temp": 30,
        },
    )
    attempts = []

    async def set_temperature(call):
        attempts.append(call.data["temperature"])
        if len(attempts) == 1:
            raise RuntimeError("temporary climate service failure")

    hass.services.async_register("climate", "set_temperature", set_temperature)
    coordinator = RoomHeatingCoordinator(
        hass,
        make_entry({"schedule": {"3": []}}),
    )
    now = datetime(2026, 12, 24, 12, 0)

    await coordinator.async_update(now=now)
    assert coordinator.status == "error"
    assert coordinator.last_target is None

    await coordinator.async_update(now=now)
    assert attempts == [17.0, 17.0]
    assert coordinator.last_target == 17.0
    assert coordinator.status == "eco"


@pytest.mark.parametrize(
    ("current_temperature", "hvac_action", "expected_direction", "expected_warning"),
    [
        (19.0, "heating", "warm", "Raum deutlich zu warm"),
        (15.0, None, "cold", "Solltemperatur wird nicht erreicht"),
    ],
)
@pytest.mark.asyncio
async def test_sustained_temperature_deviation_is_reported_after_warmup_and_15_minutes(
    hass, current_temperature, hvac_action, expected_direction, expected_warning
):
    """Setpoint changes get a warmup period before the observation window."""
    entry = make_entry({"schedule": {"3": []}})
    hass.states.async_set(
        "climate.test_room",
        "heat",
        {
            "temperature": 17,
            "current_temperature": current_temperature,
            "hvac_action": hvac_action,
            "min_temp": 5,
            "max_temp": 30,
        },
    )
    coordinator = RoomHeatingCoordinator(hass, entry)

    # Keep persistence in-memory while exercising the coordinator's real logic.
    def persist_options(options):
        entry.options = options
        coordinator.options_snapshot = dict(options)

    coordinator.update_options = persist_options
    start = datetime(2026, 12, 24, 12, 0)

    await coordinator.async_update(now=start)
    assert coordinator.data["diagnostic_warning"] is False
    assert "Reaktionszeit" in coordinator.data["diagnostic"]
    assert coordinator._deviation_direction == expected_direction

    await coordinator.async_update(now=start.replace(minute=15))
    assert coordinator.data["diagnostic_warning"] is False
    assert "wird beobachtet" in coordinator.data["diagnostic"]

    await coordinator.async_update(now=start.replace(minute=30))
    assert coordinator.data["diagnostic_warning"] is True
    assert expected_warning in coordinator.data["diagnostic"]
    assert coordinator.data["temperature_deviation"] == (
        2.0 if expected_direction == "warm" else -2.0
    )


@pytest.mark.asyncio
async def test_cooling_trend_suppresses_warm_deviation_warning(hass):
    """A room naturally cooling after a lower setpoint is not a fault."""
    entry = make_entry({"schedule": {"3": []}})
    hass.states.async_set(
        "climate.test_room",
        "heat",
        {"temperature": 17, "current_temperature": 20, "min_temp": 5, "max_temp": 30},
    )
    coordinator = RoomHeatingCoordinator(hass, entry)
    coordinator.update_options = lambda options: setattr(entry, "options", options)
    start = datetime(2026, 12, 24, 12, 0)

    await coordinator.async_update(now=start)
    for minute, temperature in ((15, 19.8), (30, 19.6)):
        hass.states.async_set(
            "climate.test_room",
            "heat",
            {"temperature": 17, "current_temperature": temperature, "min_temp": 5, "max_temp": 30},
        )
        await coordinator.async_update(now=start.replace(minute=minute))

    assert coordinator.data["diagnostic_warning"] is False
    assert "kühlt" in coordinator.data["diagnostic"]


@pytest.mark.asyncio
async def test_warming_trend_suppresses_cold_deviation_warning(hass):
    """A rising room temperature is progress after a higher setpoint."""
    entry = make_entry({"schedule": {"3": []}})
    hass.states.async_set(
        "climate.test_room",
        "heat",
        {"temperature": 17, "current_temperature": 15, "min_temp": 5, "max_temp": 30},
    )
    coordinator = RoomHeatingCoordinator(hass, entry)
    coordinator.update_options = lambda options: setattr(entry, "options", options)
    start = datetime(2026, 12, 24, 12, 0)

    await coordinator.async_update(now=start)
    for minute, temperature in ((15, 15.2), (30, 15.4)):
        hass.states.async_set(
            "climate.test_room",
            "heat",
            {"temperature": 17, "current_temperature": temperature, "min_temp": 5, "max_temp": 30},
        )
        await coordinator.async_update(now=start.replace(minute=minute))

    assert coordinator.data["diagnostic_warning"] is False
    assert "erwärmt" in coordinator.data["diagnostic"]



@pytest.mark.asyncio
async def test_deviation_timer_restarts_when_direction_changes(hass):
    """A warm-to-cold transition starts a fresh observation window."""
    entry = make_entry({"schedule": {"3": []}})
    hass.states.async_set(
        "climate.test_room",
        "heat",
        {
            "temperature": 17,
            "current_temperature": 19,
            "min_temp": 5,
            "max_temp": 30,
        },
    )
    coordinator = RoomHeatingCoordinator(hass, entry)

    def persist_options(options):
        entry.options = options
        coordinator.options_snapshot = dict(options)

    coordinator.update_options = persist_options
    start = datetime(2026, 12, 24, 12, 0)

    await coordinator.async_update(now=start)
    assert coordinator._deviation_direction == "warm"

    hass.states.async_set(
        "climate.test_room",
        "heat",
        {
            "temperature": 17,
            "current_temperature": 15,
            "min_temp": 5,
            "max_temp": 30,
        },
    )
    await coordinator.async_update(now=start.replace(minute=10))
    assert coordinator._deviation_direction == "cold"
    assert coordinator._deviation_since == start.replace(minute=25)
    assert coordinator.data["diagnostic_warning"] is False

    await coordinator.async_update(now=start.replace(minute=40))
    assert coordinator.data["diagnostic_warning"] is True
    assert "Solltemperatur wird nicht erreicht" in coordinator.data["diagnostic"]


@pytest.mark.asyncio
async def test_recovery_clears_deviation_timer_before_next_warning(hass):
    """A recovered room starts a new 15-minute window if it deviates again."""
    entry = make_entry({"schedule": {"3": []}})
    hass.states.async_set(
        "climate.test_room",
        "heat",
        {
            "temperature": 17,
            "current_temperature": 19,
            "min_temp": 5,
            "max_temp": 30,
        },
    )
    coordinator = RoomHeatingCoordinator(hass, entry)

    def persist_options(options):
        entry.options = options
        coordinator.options_snapshot = dict(options)

    coordinator.update_options = persist_options
    start = datetime(2026, 12, 24, 12, 0)

    await coordinator.async_update(now=start)
    assert coordinator._deviation_since == start.replace(minute=15)

    hass.states.async_set(
        "climate.test_room",
        "heat",
        {
            "temperature": 17,
            "current_temperature": 18,
            "min_temp": 5,
            "max_temp": 30,
        },
    )
    await coordinator.async_update(now=start.replace(minute=10))
    assert coordinator._deviation_since is None
    assert coordinator.data["diagnostic_warning"] is False

    hass.states.async_set(
        "climate.test_room",
        "heat",
        {
            "temperature": 17,
            "current_temperature": 19,
            "hvac_action": "heating",
            "min_temp": 5,
            "max_temp": 30,
        },
    )
    await coordinator.async_update(now=start.replace(minute=20))
    assert coordinator._deviation_since == start.replace(minute=35)
    assert coordinator.data["diagnostic_warning"] is False

    await coordinator.async_update(now=start.replace(minute=50))
    assert coordinator.data["diagnostic_warning"] is True
    assert "Raum deutlich zu warm" in coordinator.data["diagnostic"]



@pytest.mark.asyncio
async def test_deviation_timer_restarts_when_target_changes(hass):
    """Changing the effective target starts a fresh observation period."""
    entry = make_entry({"schedule": {"3": []}})
    hass.states.async_set(
        "climate.test_room",
        "heat",
        {"temperature": 17, "current_temperature": 19, "min_temp": 5, "max_temp": 30},
    )
    coordinator = RoomHeatingCoordinator(hass, entry)

    def persist_options(options):
        entry.options = options
        coordinator.options_snapshot = dict(options)

    coordinator.update_options = persist_options

    async def set_temperature(call):
        return None

    hass.services.async_register("climate", "set_temperature", set_temperature)
    start = datetime(2026, 12, 24, 12, 0)
    await coordinator.async_update(now=start)
    assert coordinator._deviation_since == start.replace(minute=15)

    entry.options = {**entry.options, "eco_temperature": 18}
    hass.states.async_set(
        "climate.test_room",
        "heat",
        {"temperature": 17, "current_temperature": 20, "min_temp": 5, "max_temp": 30},
    )
    await coordinator.async_update(now=start.replace(minute=10))
    assert coordinator._deviation_target == 18.0
    assert coordinator._deviation_since == start.replace(minute=25)
    assert coordinator.data["diagnostic_warning"] is False


@pytest.mark.asyncio
async def test_unavailable_thermostat_interrupts_deviation_observation(hass):
    """An unavailable thermostat clears the active deviation timer."""
    entry = make_entry({"schedule": {"3": []}})
    hass.states.async_set(
        "climate.test_room",
        "heat",
        {"temperature": 17, "current_temperature": 19, "min_temp": 5, "max_temp": 30},
    )
    coordinator = RoomHeatingCoordinator(hass, entry)

    def persist_options(options):
        entry.options = options
        coordinator.options_snapshot = dict(options)

    coordinator.update_options = persist_options
    start = datetime(2026, 12, 24, 12, 0)
    await coordinator.async_update(now=start)
    assert coordinator._deviation_since == start.replace(minute=15)

    hass.states.async_set("climate.test_room", "unavailable")
    await coordinator.async_update(now=start.replace(minute=10))
    assert coordinator._deviation_since is None
    assert coordinator._deviation_direction is None
    assert coordinator.data["diagnostic_warning"] is True
    assert coordinator.data["status"] == "unavailable"



class FakeHolidayResponse:
    def __init__(self, payload=None, error=None):
        self.payload = payload
        self.error = error

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return False

    def raise_for_status(self):
        if self.error:
            raise self.error

    async def json(self):
        return self.payload


class FakeHolidaySession:
    def __init__(self, response):
        self.response = response
        self.urls = []

    def get(self, url, timeout):
        self.urls.append((url, timeout))
        return self.response


@pytest.mark.asyncio
async def test_school_holiday_api_outage_keeps_valid_cached_holidays(hass, monkeypatch):
    """A temporary API outage must not discard a valid cached holiday period."""
    from datetime import timedelta, timezone
    import custom_components.room_heating.coordinator as coordinator_module

    now = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
    entry = make_entry({
        "school_holidays_enabled": True,
        "school_holidays_state": "SL",
        "_school_holidays_cache_state": "SL",
        "_school_holidays_cache": [
            {"bundesland": "SL", "start": "2026-12-20", "ende": "2026-12-28"}
        ],
        "_school_holidays_fetched_at": (now - timedelta(days=2)).isoformat(),
    })
    coordinator = RoomHeatingCoordinator(hass, entry)
    coordinator.update_options = lambda options: setattr(entry, "options", options)
    session = FakeHolidaySession(FakeHolidayResponse(error=RuntimeError("API offline")))
    monkeypatch.setattr(coordinator_module, "async_get_clientsession", lambda _hass: session)

    await coordinator._async_refresh_school_holidays(now)

    assert coordinator._school_holidays_active is True
    assert coordinator._school_holidays_error == "API offline"
    assert coordinator._school_holidays == [
        {"start": "2026-12-20", "ende": "2026-12-28"}
    ]
    assert session.urls == [
        ("https://schulferiendaten.de/api/v1/ferien/sl.json", 10)
    ]


@pytest.mark.asyncio
async def test_school_holiday_api_success_replaces_cache_and_marks_fetch_time(hass, monkeypatch):
    """A successful refresh validates and replaces the selected state's cache."""
    from datetime import timedelta, timezone
    import custom_components.room_heating.coordinator as coordinator_module

    now = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
    entry = make_entry({
        "school_holidays_enabled": True,
        "school_holidays_state": "SL",
        "_school_holidays_cache_state": "SL",
        "_school_holidays_cache": [
            {"bundesland": "SL", "start": "2026-01-01", "ende": "2026-01-02"}
        ],
        "_school_holidays_fetched_at": (now - timedelta(days=2)).isoformat(),
    })
    coordinator = RoomHeatingCoordinator(hass, entry)
    coordinator.update_options = lambda options: setattr(entry, "options", options)
    session = FakeHolidaySession(FakeHolidayResponse(payload=[
        {"bundesland": "SL", "start": "2026-12-23", "ende": "2026-12-27"},
        {"bundesland": "BY", "start": "2026-12-20", "ende": "2026-12-30"},
    ]))
    monkeypatch.setattr(coordinator_module, "async_get_clientsession", lambda _hass: session)

    await coordinator._async_refresh_school_holidays(now)

    assert coordinator._school_holidays_active is True
    assert coordinator._school_holidays_error is None
    assert coordinator._school_holidays == [
        {"start": "2026-12-23", "ende": "2026-12-27"}
    ]
    assert coordinator._school_holidays_last_fetch == now
    assert entry.options["_school_holidays_cache_state"] == "SL"


@pytest.mark.asyncio
async def test_school_holiday_state_change_discards_old_cache_before_fetch(hass, monkeypatch):
    """Changing the federal state must not reuse dates cached for the old state."""
    import custom_components.room_heating.coordinator as coordinator_module

    now = datetime(2026, 12, 24, 12, 0, tzinfo=__import__("datetime").timezone.utc)
    entry = make_entry({
        "school_holidays_enabled": True,
        "school_holidays_state": "BY",
        "_school_holidays_cache_state": "SL",
        "_school_holidays_cache": [
            {"bundesland": "SL", "start": "2026-12-20", "ende": "2026-12-28"}
        ],
        "_school_holidays_fetched_at": now.isoformat(),
    })
    coordinator = RoomHeatingCoordinator(hass, entry)
    coordinator.update_options = lambda options: setattr(entry, "options", options)
    session = FakeHolidaySession(FakeHolidayResponse(payload=[
        {"bundesland": "BY", "start": "2026-12-01", "ende": "2026-12-05"}
    ]))
    monkeypatch.setattr(coordinator_module, "async_get_clientsession", lambda _hass: session)

    await coordinator._async_refresh_school_holidays(now)

    assert coordinator._school_holidays == [
        {"start": "2026-12-01", "ende": "2026-12-05"}
    ]
    assert coordinator._school_holidays_active is False
    assert session.urls[0][0].endswith("/by.json")



@pytest.mark.asyncio
async def test_manual_target_is_applied_and_exposed_as_temporary_override(hass):
    """A virtual-climate target becomes the effective temporary room target."""
    entry = make_entry({"schedule": {"3": []}})
    hass.states.async_set(
        "climate.test_room",
        "heat",
        {"temperature": 17, "current_temperature": 17, "min_temp": 5, "max_temp": 30},
    )
    applied = []

    async def set_temperature(call):
        applied.append(call.data["temperature"])

    hass.services.async_register("climate", "set_temperature", set_temperature)
    coordinator = RoomHeatingCoordinator(hass, entry)
    coordinator.update_options = lambda options: setattr(entry, "options", options)

    await coordinator.async_set_manual_temperature(19.5)

    assert coordinator.data["target"] == 19.5
    assert coordinator.data["manual_override"] is True
    assert coordinator.manual_target == 19.5
    assert applied == [19.5]


@pytest.mark.asyncio
async def test_manual_target_expires_when_schedule_context_changes(hass):
    """A temporary target is discarded when the effective schedule context changes."""
    entry = make_entry({"schedule": {"3": []}})
    hass.states.async_set(
        "climate.test_room",
        "heat",
        {"temperature": 17, "current_temperature": 17, "min_temp": 5, "max_temp": 30},
    )
    applied = []

    async def set_temperature(call):
        applied.append(call.data["temperature"])

    hass.services.async_register("climate", "set_temperature", set_temperature)
    coordinator = RoomHeatingCoordinator(hass, entry)
    coordinator.update_options = lambda options: setattr(entry, "options", options)

    await coordinator.async_set_manual_temperature(19.5)
    assert coordinator.manual_target == 19.5

    entry.options = {**entry.options, "eco_temperature": 18}
    await coordinator.async_update(now=datetime(2026, 12, 24, 12, 1))

    assert coordinator.manual_target is None
    assert coordinator.data["manual_override"] is False
    assert coordinator.data["target"] == 18.0
    assert applied == [19.5, 18.0]


@pytest.mark.asyncio
async def test_manual_target_rejects_non_finite_temperature(hass):
    """Invalid manual targets must not become the active room setpoint."""
    coordinator = RoomHeatingCoordinator(hass, make_entry())
    with pytest.raises(ValueError):
        await coordinator.async_set_manual_temperature(float("nan"))
    assert coordinator.manual_target is None



@pytest.mark.asyncio
async def test_virtual_climate_exposes_source_temperature_and_effective_target(hass):
    """The Alexa-facing climate entity exposes the room's real values."""
    from custom_components.room_heating.climate import RoomHeatingClimate

    hass.states.async_set(
        "climate.test_room",
        "heat",
        {
            "temperature": 17,
            "current_temperature": 18.5,
            "min_temp": 7,
            "max_temp": 28,
        },
    )
    coordinator = RoomHeatingCoordinator(hass, make_entry())
    coordinator.data = {"target": 21.0}
    coordinator.last_update_success = True
    entity = RoomHeatingClimate(coordinator)

    assert entity.native_current_temperature == 18.5
    assert entity.current_temperature == 18.5
    assert entity.native_target_temperature == 21.0
    assert entity.target_temperature == 21.0
    assert entity.min_temp == 7.0
    assert entity.max_temp == 28.0
    assert entity.available is True


@pytest.mark.asyncio
async def test_virtual_climate_unavailable_when_source_thermostat_is_unavailable(hass):
    """The virtual entity must not appear usable if its physical source is offline."""
    from custom_components.room_heating.climate import RoomHeatingClimate

    hass.states.async_set("climate.test_room", "unavailable")
    coordinator = RoomHeatingCoordinator(hass, make_entry())
    coordinator.data = {"target": 20.0}
    coordinator.last_update_success = True
    entity = RoomHeatingClimate(coordinator)

    assert entity.available is False
    assert entity.native_current_temperature is None


@pytest.mark.asyncio
async def test_virtual_climate_set_temperature_uses_room_scheduler(hass):
    """A voice-assistant target change is routed through the temporary scheduler."""
    from custom_components.room_heating.climate import RoomHeatingClimate
    from homeassistant.const import ATTR_TEMPERATURE

    hass.states.async_set(
        "climate.test_room",
        "heat",
        {
            "temperature": 17,
            "current_temperature": 17,
            "min_temp": 5,
            "max_temp": 30,
        },
    )
    applied = []

    async def set_temperature(call):
        applied.append(call.data["temperature"])

    hass.services.async_register("climate", "set_temperature", set_temperature)
    coordinator = RoomHeatingCoordinator(hass, make_entry())
    coordinator.update_options = lambda options: None
    entity = RoomHeatingClimate(coordinator)

    await entity.async_set_temperature(**{ATTR_TEMPERATURE: 18.5})

    assert coordinator.manual_target == 18.5
    assert coordinator.data["target"] == 18.5
    assert coordinator.data["manual_override"] is True
    assert applied == [18.5]



@pytest.mark.asyncio
async def test_notification_channels_are_independent_and_only_run_on_warning_edges(
    hass, monkeypatch
):
    """A failed channel must not block others or repeat until warning recovery."""
    import custom_components.room_heating.coordinator as coordinator_module

    entry = make_entry({
        "notify_ha_action": [{"action": "test.notify_ha"}],
        "notify_mobile_action": [{"action": "test.notify_mobile"}],
        "notify_alexa_action": [{"action": "test.notify_alexa"}],
    })
    coordinator = RoomHeatingCoordinator(hass, entry)
    calls = []

    class FakeScript:
        def __init__(self, _hass, sequence, name, _domain):
            self.sequence = sequence
            self.name = name

        async def async_run(self, variables=None, context=None):
            action = self.sequence[0]["action"]
            calls.append((action, variables, context))
            if action == "test.notify_mobile":
                raise RuntimeError("mobile channel unavailable")

    async def validate_actions(_hass, sequence):
        return sequence

    monkeypatch.setattr(coordinator_module, "Script", FakeScript)
    monkeypatch.setattr(
        coordinator_module, "async_validate_actions_config", validate_actions
    )

    await coordinator._async_notify_diagnostic(
        True, "Raum deutlich zu warm", current_temperature=20, target=18
    )
    assert [call[0] for call in calls] == [
        "test.notify_ha", "test.notify_mobile", "test.notify_alexa"
    ]
    assert all(call[1]["room_name"] == "Test room" for call in calls)
    assert all(call[1]["current_temperature"] == 20 for call in calls)
    assert all(call[1]["target_temperature"] == 18 for call in calls)
    assert all(call[2] is not None for call in calls)

    # A persistent warning does not send duplicate notifications.
    await coordinator._async_notify_diagnostic(True, "Raum deutlich zu warm: weiterhin auffällig")
    assert len(calls) == 3

    # Recovery rearms the next warning edge.
    await coordinator._async_notify_diagnostic(False, "Keine Auffälligkeit")
    await coordinator._async_notify_diagnostic(True, "Raum deutlich zu warm: erneut auffällig")
    assert len(calls) == 6


@pytest.mark.asyncio
async def test_notification_action_templates_are_rendered(hass, monkeypatch):
    """Action selector strings become renderable HA templates before Script runs."""
    from homeassistant.helpers.template import Template
    import custom_components.room_heating.coordinator as coordinator_module

    entry = make_entry({
        "notify_ha_action": [{
            "action": "persistent_notification.create",
            "data": {
                "message": "{{ message }}",
                "title": "Room Heating – {{ room_name }}",
            },
        }],
    })
    coordinator = RoomHeatingCoordinator(hass, entry)
    rendered = []

    class FakeScript:
        def __init__(self, _hass, sequence, _name, _domain):
            self.sequence = sequence

        async def async_run(self, variables=None, context=None):
            data = self.sequence[0]["data"]
            rendered.append({
                key: value.async_render(variables, parse_result=False)
                if isinstance(value, Template) else value
                for key, value in data.items()
            })

    async def validate_actions(_hass, sequence):
        return sequence

    monkeypatch.setattr(coordinator_module, "Script", FakeScript)
    monkeypatch.setattr(
        coordinator_module, "async_validate_actions_config", validate_actions
    )

    await coordinator._async_notify_diagnostic(True, "Raum deutlich zu warm")

    assert rendered
    assert rendered[0]["title"] == "Room Heating – Test room"
    assert "Heizungswarnung – Test room" in rendered[0]["message"]
    assert "{{" not in rendered[0]["message"]



@pytest.mark.asyncio
async def test_two_rooms_keep_school_holiday_data_independent(hass, monkeypatch):
    """Each room uses and caches only the federal state selected for that room."""
    from datetime import timezone
    import custom_components.room_heating.coordinator as coordinator_module

    now = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
    saarland_entry = make_entry({
        "school_holidays_enabled": True,
        "school_holidays_state": "SL",
    })
    bavaria_entry = make_entry({
        "school_holidays_enabled": True,
        "school_holidays_state": "BY",
    })
    bavaria_entry.entry_id = "bavaria_room"
    bavaria_entry.title = "Bavaria room"
    bavaria_entry.data = {"room_name": "Bavaria room", "climate_entity": "climate.test_room"}

    saarland_session = FakeHolidaySession(FakeHolidayResponse(payload=[
        {"bundesland": "SL", "start": "2026-12-20", "ende": "2026-12-28"},
        {"bundesland": "BY", "start": "2026-12-01", "ende": "2026-12-05"},
    ]))
    bavaria_session = FakeHolidaySession(FakeHolidayResponse(payload=[
        {"bundesland": "BY", "start": "2026-12-01", "ende": "2026-12-05"},
        {"bundesland": "SL", "start": "2026-12-20", "ende": "2026-12-28"},
    ]))
    sessions = iter([saarland_session, bavaria_session])
    monkeypatch.setattr(
        coordinator_module, "async_get_clientsession", lambda _hass: next(sessions)
    )

    saarland = RoomHeatingCoordinator(hass, saarland_entry)
    bavaria = RoomHeatingCoordinator(hass, bavaria_entry)
    saarland.update_options = lambda options: setattr(saarland_entry, "options", options)
    bavaria.update_options = lambda options: setattr(bavaria_entry, "options", options)

    await saarland._async_refresh_school_holidays(now)
    await bavaria._async_refresh_school_holidays(now)

    assert saarland._school_holidays == [
        {"start": "2026-12-20", "ende": "2026-12-28"}
    ]
    assert bavaria._school_holidays == [
        {"start": "2026-12-01", "ende": "2026-12-05"}
    ]
    assert saarland_entry.options["_school_holidays_cache_state"] == "SL"
    assert bavaria_entry.options["_school_holidays_cache_state"] == "BY"
    assert saarland_session.urls[0][0].endswith("/sl.json")
    assert bavaria_session.urls[0][0].endswith("/by.json")



@pytest.mark.asyncio
async def test_trv_temperature_source_and_low_battery_warnings_are_exposed(hass):
    """Selected TRV source problems and low battery remain visible per room."""
    hass.states.async_set(
        "climate.test_room",
        "heat",
        {
            "temperature": 17,
            "current_temperature": 17,
            "min_temp": 5,
            "max_temp": 30,
        },
    )
    hass.states.async_set(
        "select.trv_living_room_temperature_sensor",
        "local_temperature",
        {"friendly_name": "Living room TRV temperature source"},
    )
    hass.states.async_set(
        "select.trv_bedroom_temperature_sensor",
        "remote_source_offline",
        {"friendly_name": "Bedroom TRV temperature source"},
    )
    hass.states.async_set("sensor.trv_battery", "18", {"unit_of_measurement": "%"})

    coordinator = RoomHeatingCoordinator(
        hass,
        make_entry({
            "trv_temperature_sensor_selectors": [
                "select.trv_living_room_temperature_sensor",
                "select.trv_bedroom_temperature_sensor",
            ],
            "battery_entity": "sensor.trv_battery",
        }),
    )
    await coordinator.async_update(now=datetime(2026, 12, 24, 12, 0))

    assert coordinator.data["diagnostic_warning"] is True
    assert "local_temperature" in coordinator.data["diagnostic"]
    assert "remote_source_offline" in coordinator.data["diagnostic"]
    assert "18 %" in coordinator.data["diagnostic"]
    assert coordinator.data["battery_level"] == 18
    assert len(coordinator.data["trv_temperature_sources"]) == 2


@pytest.mark.asyncio
async def test_trv_and_battery_diagnostics_remain_visible_when_thermostat_unavailable(hass):
    """Independent TRV diagnostics are not hidden by a missing room thermostat."""
    hass.states.async_set(
        "select.trv_temperature_sensor",
        "local_temperature",
        {"friendly_name": "TRV temperature source"},
    )
    hass.states.async_set("sensor.trv_battery", "unavailable")

    coordinator = RoomHeatingCoordinator(
        hass,
        make_entry({
            "trv_temperature_sensor_selectors": ["select.trv_temperature_sensor"],
            "battery_entity": "sensor.trv_battery",
        }),
    )
    start = datetime(2026, 12, 24, 12, 0)
    await coordinator.async_update(now=start)

    assert coordinator.data["status"] == "unavailable"
    # A confirmed TRV source fault is actionable even during startup.
    assert coordinator.data["diagnostic_warning"] is True
    assert "TRV temperature source" in coordinator.data["diagnostic"]
    assert "Batteriesensor nicht verfügbar" not in coordinator.data["diagnostic"]

    await coordinator.async_update(now=start + timedelta(minutes=5))
    assert "Batteriesensor nicht verfügbar" in coordinator.data["diagnostic"]



@pytest.mark.asyncio
async def test_recovered_trv_and_battery_warning_can_notify_again(hass, monkeypatch):
    """A recovered diagnostic clears its warning and a later fault notifies again."""
    import custom_components.room_heating.coordinator as coordinator_module

    hass.states.async_set(
        "climate.test_room",
        "heat",
        {
            "temperature": 17,
            "current_temperature": 17,
            "min_temp": 5,
            "max_temp": 30,
        },
    )
    hass.states.async_set(
        "select.trv_temperature_sensor",
        "remote_source_offline",
        {"friendly_name": "TRV temperature source"},
    )
    hass.states.async_set("sensor.trv_battery", "18", {"unit_of_measurement": "%"})

    entry = make_entry({
        "trv_temperature_sensor_selectors": ["select.trv_temperature_sensor"],
        "battery_entity": "sensor.trv_battery",
        "notify_ha_action": [{"action": "test.notify"}],
    })
    coordinator = RoomHeatingCoordinator(hass, entry)
    notifications = []

    class FakeScript:
        def __init__(self, _hass, _sequence, _name, _domain):
            pass

        async def async_run(self, variables=None, context=None):
            notifications.append((variables, context))

    monkeypatch.setattr(coordinator_module, "Script", FakeScript)
    now = datetime(2026, 12, 24, 12, 0)

    await coordinator.async_update(now=now)
    assert coordinator.data["diagnostic_warning"] is True
    assert len(notifications) == 1
    assert notifications[0][0]["room_name"] == "Test room"
    assert notifications[0][1] is not None

    # Both independent faults recover: normal source and healthy battery.
    hass.states.async_set(
        "select.trv_temperature_sensor",
        "external",
        {"friendly_name": "TRV temperature source"},
    )
    hass.states.async_set("sensor.trv_battery", "65", {"unit_of_measurement": "%"})
    await coordinator.async_update(now=now)
    assert coordinator.data["diagnostic_warning"] is False
    assert len(notifications) == 1

    # A new source failure creates a fresh warning edge.
    hass.states.async_set(
        "select.trv_temperature_sensor",
        "remote_source_offline",
        {"friendly_name": "TRV temperature source"},
    )
    await coordinator.async_update(now=now)
    assert coordinator.data["diagnostic_warning"] is True
    assert len(notifications) == 2
    assert "TRV" in notifications[-1][0]["message"]

@pytest.mark.asyncio
@pytest.mark.parametrize("thermostat_available", [False, True])
async def test_startup_missing_entities_warn_only_if_still_missing_after_grace(
    hass, monkeypatch, thermostat_available
):
    """Missing states during boot are not faults; persistent missing states notify once."""
    import custom_components.room_heating.coordinator as coordinator_module

    if thermostat_available:
        hass.states.async_set(
            "climate.test_room", "heat", {"temperature": 17, "current_temperature": 17}
        )
    else:
        hass.states.async_set("climate.test_room", "unavailable")
    hass.states.async_set("select.trv_temperature_sensor", "unavailable")
    hass.states.async_set("sensor.trv_battery", "unknown")
    entry = make_entry({
        "schedule": {"3": []},
        "trv_temperature_sensor_selectors": ["select.trv_temperature_sensor"],
        "battery_entity": "sensor.trv_battery",
        "notify_ha_action": [{"action": "test.notify"}],
        "notify_mobile_action": [{"action": "test.notify"}],
        "notify_alexa_action": [{"action": "test.notify"}],
    })
    coordinator = RoomHeatingCoordinator(hass, entry)
    coordinator.update_options = lambda options: setattr(entry, "options", options)
    notifications = []

    class FakeScript:
        def __init__(self, _hass, _sequence, _name, _domain):
            pass

        async def async_run(self, variables=None, context=None):
            notifications.append(variables["message"])

    monkeypatch.setattr(coordinator_module, "Script", FakeScript)
    start = datetime(2026, 12, 24, 12, 0)
    for elapsed in (timedelta(), timedelta(minutes=4, seconds=59)):
        await coordinator.async_update(now=start + elapsed)
        assert not coordinator.data["diagnostic_warning"]
        assert "Anlaufzeit" in coordinator.data["diagnostic"]
        assert notifications == []
        assert coordinator.data["trv_temperature_sources"][0]["state"] == "unavailable"

    await coordinator.async_update(now=start + timedelta(minutes=5))
    assert coordinator.data["diagnostic_warning"]
    assert "TRV-Temperaturquellen-Status nicht verfügbar" in coordinator.data["diagnostic"]
    assert "Batteriesensor nicht verfügbar" in coordinator.data["diagnostic"]
    assert ("Thermostat nicht verfügbar" in coordinator.data["diagnostic"]) == (
        not thermostat_available
    )
    assert len(notifications) == 3
    await coordinator.async_update(now=start + timedelta(minutes=6))
    assert len(notifications) == 3


@pytest.mark.asyncio
async def test_startup_recovery_and_later_outage_warns_immediately(hass, monkeypatch):
    """Each entity leaves its startup grace as soon as it provides a state."""
    import custom_components.room_heating.coordinator as coordinator_module

    entry = make_entry({
        "schedule": {"3": []},
        "trv_temperature_sensor_selectors": ["select.trv_temperature_sensor"],
        "battery_entity": "sensor.trv_battery",
        "notify_ha_action": [{"action": "test.notify"}],
    })
    coordinator = RoomHeatingCoordinator(hass, entry)
    coordinator.update_options = lambda options: setattr(entry, "options", options)
    notifications = []

    class FakeScript:
        def __init__(self, _hass, _sequence, _name, _domain):
            pass

        async def async_run(self, variables=None, context=None):
            notifications.append(variables["message"])

    monkeypatch.setattr(coordinator_module, "Script", FakeScript)
    start = datetime(2026, 12, 24, 12, 0)
    await coordinator.async_update(now=start)
    assert not coordinator.data["diagnostic_warning"]

    hass.states.async_set(
        "climate.test_room", "heat", {"temperature": 17, "current_temperature": 17}
    )
    hass.states.async_set("select.trv_temperature_sensor", "external")
    hass.states.async_set("sensor.trv_battery", "65")
    await coordinator.async_update(now=start + timedelta(minutes=1))
    assert coordinator.data["diagnostic"] == "Keine Auffälligkeit"
    assert notifications == []

    # Loss of previously available sensors is not hidden by the grace period.
    hass.states.async_set("select.trv_temperature_sensor", "unavailable")
    hass.states.async_set("sensor.trv_battery", "unknown")
    await coordinator.async_update(now=start + timedelta(minutes=2))
    assert coordinator.data["diagnostic_warning"]
    assert "TRV-Temperaturquellen-Status nicht verfügbar" in coordinator.data["diagnostic"]
    assert "Batteriesensor nicht verfügbar" in coordinator.data["diagnostic"]
    assert len(notifications) == 1

    # Both recover, and a later thermostat outage has its own warning edge.
    hass.states.async_set("select.trv_temperature_sensor", "external")
    hass.states.async_set("sensor.trv_battery", "65")
    await coordinator.async_update(now=start + timedelta(minutes=3))
    assert not coordinator.data["diagnostic_warning"]
    hass.states.async_set("climate.test_room", "unavailable")
    await coordinator.async_update(now=start + timedelta(minutes=4))
    assert coordinator.data["diagnostic_warning"]
    assert "Thermostat nicht verfügbar" in coordinator.data["diagnostic"]
    assert len(notifications) == 2


@pytest.mark.asyncio
async def test_missing_current_temperature_during_startup(hass):
    """A climate entity may be present before its temperature attribute is loaded."""
    hass.states.async_set("climate.test_room", "heat", {"temperature": 17})
    entry = make_entry({"schedule": {"3": []}})
    coordinator = RoomHeatingCoordinator(hass, entry)
    coordinator.update_options = lambda options: setattr(entry, "options", options)
    start = datetime(2026, 12, 24, 12, 0)
    await coordinator.async_update(now=start)
    assert not coordinator.data["diagnostic_warning"]
    assert "Anlaufzeit" in coordinator.data["diagnostic"]

    await coordinator.async_update(now=start + timedelta(minutes=5))
    assert coordinator.data["diagnostic_warning"]
    assert "Raumtemperatur des ausgewählten Thermostats nicht verfügbar" in coordinator.data["diagnostic"]
