"""Focused tests for the school-holiday options selector."""

from types import SimpleNamespace

from homeassistant.helpers import selector
import voluptuous as vol

from custom_components.room_heating.config_flow import (
    DAY_NAMES,
    RoomHeatingConfigFlow,
    RoomHeatingOptionsFlow,
)
from custom_components.room_heating.const import (
    CONF_SCHOOL_HOLIDAYS_ENABLED,
    CONF_SCHOOL_HOLIDAYS_STATE,
    CONF_NOTIFY_HA_ACTION,
    CONF_NOTIFY_MOBILE_ACTION,
    CONF_NOTIFY_ALEXA_ACTION,
    DEFAULT_SCHEDULE,
    SCHOOL_HOLIDAY_STATES,
)


def _schema(current=None):
    return RoomHeatingOptionsFlow._schema(
        SimpleNamespace(),
        current or {},
        DEFAULT_SCHEDULE,
    )


def _creation_schema():
    return RoomHeatingConfigFlow._user_schema()


def _key_for(schema, field):
    return next(key for key in schema.schema if getattr(key, "schema", None) == field)


def _default(key):
    default = key.default
    if callable(default):
        default = default()
    return None if default is vol.UNDEFINED else default


def test_school_holiday_state_has_no_implicit_federal_state_default():
    schema = _schema()
    state_key = _key_for(schema, CONF_SCHOOL_HOLIDAYS_STATE)

    assert _default(state_key) is None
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

    assert _default(enabled_key) is False


def test_new_room_can_enable_school_holidays_and_select_a_state():
    schema = _creation_schema()
    enabled_key = _key_for(schema, CONF_SCHOOL_HOLIDAYS_ENABLED)
    state_key = _key_for(schema, CONF_SCHOOL_HOLIDAYS_STATE)

    assert _default(enabled_key) is False
    state_selector = schema.schema[state_key]
    assert isinstance(state_selector, selector.SelectSelector)
    assert {
        option["value"] for option in state_selector.config["options"]
    } == set(SCHOOL_HOLIDAY_STATES)


def test_all_seven_schedule_days_remain_in_options_schema():
    schema = _schema()

    for day in DAY_NAMES:
        assert _key_for(schema, f"day_{day}") in schema.schema


def test_holiday_schedule_fields_are_hidden_from_options_flow():
    schema = _schema()
    fields = {getattr(key, "schema", key) for key in schema.schema}

    for day in DAY_NAMES:
        assert f"holiday_day_{day}" not in fields


def test_notification_action_selectors_preserve_each_channel_independently():
    configured = {
        CONF_NOTIFY_HA_ACTION: [{"action": "persistent_notification.create"}],
        CONF_NOTIFY_MOBILE_ACTION: [{"action": "notify.mobile_app_phone"}],
        CONF_NOTIFY_ALEXA_ACTION: [{"action": "notify.alexa_media"}],
    }
    schema = _schema(configured)

    for field, actions in configured.items():
        if field == CONF_NOTIFY_ALEXA_ACTION:
            assert all(getattr(key, "schema", key) != field for key in schema.schema)
            continue
        key = _key_for(schema, field)
        assert isinstance(schema.schema[key], selector.ActionSelector)
        assert _default(key) == actions

