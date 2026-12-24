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
