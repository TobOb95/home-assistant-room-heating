"""Restart and restoration tests for Room Heating coordinators."""

from datetime import datetime, timezone

import pytest

from custom_components.room_heating.coordinator import RoomHeatingCoordinator


def _entry(options):
    return type("Entry", (), {
        "entry_id": "living_room",
        "title": "Living room",
        "data": {"room_name": "Living room", "climate_entity": "climate.living_room"},
        "options": {
            "climate_entity": "climate.living_room",
            "eco_temperature": 17,
            "comfort_temperature": 21,
            "vacation_temperature": 16,
            "vacation": True,
            **options,
        },
    })()


def test_new_coordinator_restores_active_temperature_deviation_state(hass):
    """A new coordinator after restart resumes the persisted observation window."""
    started = datetime(2026, 12, 24, 8, 15, tzinfo=timezone.utc)
    entry = _entry({
        "_deviation_since": started.isoformat(),
        "_deviation_direction": "warm",
        "_deviation_target": 18.0,
    })

    coordinator = RoomHeatingCoordinator(hass, entry)

    assert coordinator._deviation_since == started
    assert coordinator._deviation_direction == "warm"
    assert coordinator._deviation_target == 18.0


@pytest.mark.asyncio
async def test_new_coordinator_restores_school_holiday_cache_without_refetch(hass, monkeypatch):
    """A fresh validated holiday cache survives restart and remains usable."""
    import custom_components.room_heating.coordinator as coordinator_module

    fetched_at = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
    entry = _entry({
        "vacation": False,
        "school_holidays_enabled": True,
        "school_holidays_state": "SL",
        "holiday_schedule": {
            str(datetime(2026, 12, 24).weekday()): [
                {"start": "09:00", "end": "13:00", "temperature": 19}
            ]
        },
        "_school_holidays_cache": [
            {"bundesland": "SL", "start": "2026-12-20", "ende": "2026-12-28"}
        ],
        "_school_holidays_fetched_at": fetched_at.isoformat(),
        "_school_holidays_cache_state": "SL",
    })

    def unexpected_session(_hass):
        raise AssertionError("fresh cache should not trigger an API request")

    monkeypatch.setattr(coordinator_module, "async_get_clientsession", unexpected_session)
    coordinator = RoomHeatingCoordinator(hass, entry)

    # This unit test uses a lightweight entry rather than a registered HA
    # ConfigEntry, so persist option updates on the in-memory test object.
    def persist_options(options):
        entry.options = options
        coordinator.options_snapshot = dict(options)

    coordinator.update_options = persist_options

    await coordinator._async_refresh_school_holidays(
        datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
    )

    assert coordinator._school_holidays == [
        {"start": "2026-12-20", "ende": "2026-12-28"}
    ]
    assert coordinator._school_holidays_active is True
    assert coordinator._school_holidays_state_code == "SL"
    assert coordinator.vacation is False
    assert coordinator.target_temperature(
        datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
    ) == (19.0, "holiday_comfort")
