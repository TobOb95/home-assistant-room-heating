"""Runtime tests for the Room Heating coordinator with Home Assistant fixtures."""
from datetime import datetime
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


@pytest.mark.asyncio
async def test_unavailable_thermostat_sets_unavailable_status(hass):
    """An unavailable source thermostat is reported without calling its service."""
    coordinator = RoomHeatingCoordinator(hass, make_entry())
    await coordinator.async_update(now=datetime(2026, 12, 24, 12, 0))

    assert coordinator.status == "unavailable"
    assert coordinator.data["status"] == "unavailable"
    assert "nicht verfügbar" in coordinator.data["diagnostic"].lower()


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
    ("current_temperature", "expected_direction", "expected_warning"),
    [
        (19.0, "warm", "Raum deutlich zu warm"),
        (15.0, "cold", "Solltemperatur wird nicht erreicht"),
    ],
)
@pytest.mark.asyncio
async def test_sustained_temperature_deviation_is_reported_after_15_minutes(
    hass, current_temperature, expected_direction, expected_warning
):
    """Both warm and cold deviations warn only after the observation window."""
    entry = make_entry({"schedule": {"3": []}})
    hass.states.async_set(
        "climate.test_room",
        "heat",
        {
            "temperature": 17,
            "current_temperature": current_temperature,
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
    assert "wird beobachtet" in coordinator.data["diagnostic"]
    assert coordinator._deviation_direction == expected_direction

    await coordinator.async_update(now=start.replace(minute=15))
    assert coordinator.data["diagnostic_warning"] is True
    assert expected_warning in coordinator.data["diagnostic"]
    assert coordinator.data["temperature_deviation"] == (
        2.0 if expected_direction == "warm" else -2.0
    )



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
    assert coordinator._deviation_since == start.replace(minute=10)
    assert coordinator.data["diagnostic_warning"] is False

    await coordinator.async_update(now=start.replace(minute=25))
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
    assert coordinator._deviation_since == start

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
            "min_temp": 5,
            "max_temp": 30,
        },
    )
    await coordinator.async_update(now=start.replace(minute=20))
    assert coordinator._deviation_since == start.replace(minute=20)
    assert coordinator.data["diagnostic_warning"] is False

    await coordinator.async_update(now=start.replace(minute=35))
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
    assert coordinator._deviation_since == start

    entry.options = {**entry.options, "eco_temperature": 18}
    hass.states.async_set(
        "climate.test_room",
        "heat",
        {"temperature": 17, "current_temperature": 19, "min_temp": 5, "max_temp": 30},
    )
    await coordinator.async_update(now=start.replace(minute=10))
    assert coordinator._deviation_target == 18.0
    assert coordinator._deviation_since == start.replace(minute=10)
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
    assert coordinator._deviation_since == start

    hass.states.async_set("climate.test_room", "unavailable")
    await coordinator.async_update(now=start.replace(minute=10))
    assert coordinator._deviation_since is None
    assert coordinator._deviation_direction is None
    assert coordinator.data["diagnostic_warning"] is True
    assert coordinator.data["status"] == "unavailable"
