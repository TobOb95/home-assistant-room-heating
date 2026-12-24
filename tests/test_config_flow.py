"""Focused tests for the school-holiday options selector."""

from types import SimpleNamespace

from homeassistant.helpers import selector
import voluptuous as vol

from custom_components.room_heating.config_flow import (
    DAY_NAMES,
    RoomHeatingOptionsFlow,
)
from custom_components.room_heating.const import (
    CONF_SCHOOL_HOLIDAYS_ENABLED,
    CONF_SCHOOL_HOLIDAYS_STATE,
    DEFAULT_SCHEDULE,
    SCHOOL_HOLIDAY_STATES,
)


def _schema(current=None):
    return RoomHeatingOptionsFlow._schema(
        SimpleNamespace(),
        current or {},
        DEFAULT_SCHEDULE,
    )


def _key_for(schema, field):
    return next(key for key in schema.schema if getattr(key, "schema", None) == field)


def test_school_holiday_state_has_no_implicit_federal_state_default():
    schema = _schema()
    state_key = _key_for(schema, CONF_SCHOOL_HOLIDAYS_STATE)

    assert state_key.default() is None
    state_selector = schema.schema[state_key]
    assert isinstance(state_selector, selector.SelectSelector)
    assert {
        option["value"] for option in state_selector.config["options"]
    } == set(SCHOOL_HOLIDAY_STATES)


def test_existing_selected_state_is_preserved_without_becoming_global_default():
    schema = _schema({CONF_SCHOOL_HOLIDAYS_STATE: "BY"})
    state_key = _key_for(schema, CONF_SCHOOL_HOLIDAYS_STATE)

    assert state_key.default() == "BY"


def test_school_holidays_are_disabled_by_default():
    schema = _schema()
    enabled_key = _key_for(schema, CONF_SCHOOL_HOLIDAYS_ENABLED)

    assert enabled_key.default() is False


def test_all_seven_schedule_days_remain_in_options_schema():
    schema = _schema()

    for day in DAY_NAMES:
        assert _key_for(schema, f"day_{day}") in schema.schema
