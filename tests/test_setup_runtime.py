"""Runtime tests for config-entry setup and unload lifecycle."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from custom_components.room_heating import async_unload_entry
from custom_components.room_heating.const import DOMAIN


@pytest.mark.asyncio
async def test_unload_removes_only_the_matching_room_coordinator(hass):
    """Removing one room must not disturb another configured room."""
    first = SimpleNamespace(entry_id="living_room")
    second = SimpleNamespace(entry_id="bedroom")
    first_coordinator = object()
    second_coordinator = object()
    hass.data[DOMAIN] = {
        first.entry_id: first_coordinator,
        second.entry_id: second_coordinator,
    }
    hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)

    result = await async_unload_entry(hass, first)

    assert result is True
    assert hass.data[DOMAIN] == {second.entry_id: second_coordinator}
    hass.config_entries.async_unload_platforms.assert_awaited_once_with(
        first, ["sensor", "switch", "binary_sensor", "climate"]
    )


@pytest.mark.asyncio
async def test_failed_unload_keeps_room_coordinator_registered(hass):
    """A failed platform unload must retain its coordinator for live entities."""
    entry = SimpleNamespace(entry_id="living_room")
    coordinator = object()
    hass.data[DOMAIN] = {entry.entry_id: coordinator}
    hass.config_entries.async_unload_platforms = AsyncMock(return_value=False)

    result = await async_unload_entry(hass, entry)

    assert result is False
    assert hass.data[DOMAIN][entry.entry_id] is coordinator
