"""Shared pytest fixtures for Room Heating tests."""

import pytest


@pytest.fixture
def mock_bluetooth_adapters():
    """Skip Home Assistant's Bluetooth adapter patching.

    Room Heating does not interact with Bluetooth directly; Zigbee devices are
    exposed through Home Assistant entities. This also keeps the tests
    independent of the Bluetooth test helper implementation.
    """
    yield
