# Room Heating – Heating schedules for Home Assistant

<p align="center">
  <img src="https://raw.githubusercontent.com/TobOb95/home-assistant-room-heating/main/assets/room-heating-logo.svg" alt="Room Heating logo" width="180">
</p>

[Deutsche Dokumentation](README.md) · **English**

Room Heating adds weekly heating schedules and a dashboard card to Home Assistant. It works with existing Home Assistant climate entities, including Better Thermostat. Room Heating sends the scheduled target temperature to the selected climate entity and also creates one virtual climate entity per room. The virtual entity represents the Room Heating target and allows external setpoint changes, for example through a compatible voice assistant.

**Current test version: 1.0.6-beta.7** · [View all releases](https://github.com/TobOb95/home-assistant-room-heating/releases)

## Features

- Weekly schedules with multiple heating periods per day
- Comfort, Eco, and vacation temperatures per room
- Manual vacation mode and automatic school holidays per room and German federal state
- Current room temperature, thermostat target, heating status, and active schedule period on the dashboard card
- Temporary target-temperature adjustments using plus/minus controls on the card
- Window status and heating-block information from Better Thermostat
- Room-temperature diagnostics for deviations above or below the target
- Optional battery sensor for Zigbee2MQTT radiator valves, with a warning at 20% or less
- One virtual climate entity per room for external setpoint control
- Multiple rooms and thermostats in one dashboard

Create a separate Room Heating entry and dashboard card for each room. Each entry uses the climate entity you select for that room.

## Requirements

- Home Assistant 2024.11 or newer
- [HACS](https://www.hacs.xyz/)
- An existing Home Assistant climate entity for each room

Better Thermostat is optional. When selected, Room Heating can also display Better Thermostat-specific information, such as window-related heating blocks.

Some optional frontend conveniences require newer Home Assistant versions: local brand images are supported from Home Assistant 2026.3, and automatic room suggestions in the card editor are available from Home Assistant 2026.6. The integration and card can be used without these conveniences.

## Installation with HACS

Room Heating is hosted in a public GitHub repository and is not currently part of the default HACS repository list. Add it as a custom repository:

1. Open **HACS**.
2. Open the **⋮** menu and select **Custom repositories**.
3. Add `TobOb95/home-assistant-room-heating` and select **Integration** as the category.
4. Open Room Heating in HACS and select **Download**.
5. Restart Home Assistant.
6. Go to **Settings → Devices & services → Add integration**, search for **Room Heating**, and select it.
7. Enter a room name, select the climate entity for that room, and set the Comfort and Eco temperatures. You can optionally enable automatic school holidays and select your federal state.

Repeat the setup for every room you want to manage. Select the climate entity that controls that particular room.

## Add the dashboard card

1. Open the dashboard, select **Edit dashboard → Add card**.
2. Search for **Room Heating Scheduler** (the displayed name may be translated).
3. Select the room and save the card. If the selected entity is Better Thermostat and it has a window sensor configured, the card can display its window status. For other climate entities, you can optionally select window sensors in the card editor.

If the card does not appear in the card picker, check **Settings → Dashboards → Resources**. The JavaScript resource should be listed once, with the resource type **JavaScript module**:

```text
/api/room_heating/room-heating-card.js
```

If an older Room Heating resource is already listed with a version suffix such as `?v=1.0.5`, edit that resource and remove the suffix starting with `?`. Do not add a duplicate resource. The fixed URL remains the same after future updates. Then reload the dashboard.

A YAML card is also supported. Replace the example entity with the heating target sensor of the Room Heating room you want to display:

```yaml
type: custom:room-heating-scheduler-card
entity: sensor.living_room_heating_target
window_entities:
  - binary_sensor.living_room_window
```

From Home Assistant 2026.6, the card editor can also suggest a matching room when you first select its heating target sensor.

## Temperature diagnostics and radiator valve batteries

You can select any Home Assistant climate entity in the Room Heating settings. Room Heating sends the scheduled target temperature to that entity. If the selected entity provides Better Thermostat attributes such as `heating_blocked_by`, Room Heating can use them for additional diagnostics.

The temperature diagnostic uses the room temperature reported by the selected climate entity. After a target change, a deviation of at least 1.5 °C gets a 15-minute warm-up period. If it persists for a further 15 minutes, Room Heating reports a warning. Both directions are monitored: a room that becomes significantly warmer than requested and a room that does not reach the requested temperature. The warm-up and observation periods restart if the deviation changes direction or the target temperature changes. Their state is stored in the room entry options and continues after a Home Assistant restart.

The diagnostic is exposed as a sensor and a warning binary sensor. Room temperature and the temperature difference are also provided as sensors.

Optionally, select a battery-classified sensor for the radiator valve. Room Heating displays a warning when the reported battery level is 20% or lower. Zigbee2MQTT may report battery values with a delay, so this value is an indication and not necessarily a live measurement.

If you use a Zigbee2MQTT TRVZB with an external temperature source, select the TRVZB's **Temperature sensor** `select` entity under **Monitor TRVZB external temperature source selector**. Room Heating monitors its state and warns if the external source fails (`remote_source_offline`), falls back to the internal sensor (`local_temperature`), or the selector becomes unavailable. This field does not select a room temperature sensor or change the source. The external temperature must be sent to the TRVZB separately. Select this entity only when an external source is expected; otherwise leave the field empty. Do not select unrelated entities such as **Screen orientation** or **Source 1 temperature state**.

## Virtual room thermostat and Alexa

In addition to the selected physical climate entity, Room Heating creates a virtual climate entity for each room. Temperature changes sent to this virtual entity become temporary Room Heating targets and remain active until the next change of the active schedule period. The selected physical thermostat remains the device that controls the heating; the virtual entity does not replace it.

For voice control, you can expose the virtual climate entity through the Home Assistant Alexa Smart Home integration. Then run device discovery in the Alexa app. Setpoint changes through the thermostat feature are supported when the entity is exposed and successfully discovered by Alexa. Actual Alexa discovery and voice control must be verified in each individual installation.

## Automatic school holidays

In each room's settings, you can enable **Automatic school holidays** and select one of the 16 German federal states. During a published school-holiday period, that room automatically follows its separate holiday schedule, which you can edit with the **Holiday plan (automatic school holidays)** selector on the card. Manual vacation mode remains separate and continues to use the vacation temperature. After the holiday period ends, the regular weekly schedule resumes.

Holiday dates are retrieved from the public JSON API provided by [schulferiendaten.de](https://schulferiendaten.de/). The data is cached in the room entry options and restored after a Home Assistant restart. Room Heating normally requests updated data at most once per day. After a request error, it waits at least six hours before retrying. Cached valid dates remain available during a temporary API outage. A cache belonging to a different selected federal state is not reused.

The API currently provides published dates for 2025 through 2030. Dates that have not yet been announced are not included. Individual movable school-specific days off may be missing.

**Data source:** [School holiday data from schulferiendaten.de](https://schulferiendaten.de/). The API permits private and commercial use when the source is visibly credited. Dates are provided without guarantee; official publications by the relevant education ministries take precedence.

## Notifications

During setup and in each room's settings, you can configure action sequences for Home Assistant notifications and mobile push messages. Use the action editor to select the services or devices available in your installation. Unconfigured channels remain disabled. `{{ message }}` contains a readable room-specific notification, while `{{ diagnostic }}` retains the technical diagnostic state. `{{ notification_title }}` provides a matching title. Mobile push is sent only for confirmed problems, such as a sustained temperature deviation, an unreachable thermostat, or a failed sensor. A heating block caused by an open window remains visible as a diagnostic and Home Assistant notification, but does not trigger a mobile push by itself. Alexa speech notifications are currently hidden from the UI; any previously saved actions are retained.

## Schedules and temperatures

- During an enabled heating period, Room Heating uses that period's target temperature.
- Outside enabled heating periods, the Eco temperature applies.
- When vacation mode is active, the vacation temperature applies.
- Room Heating sends the target temperature to the selected climate entity. That entity or its thermostat integration is responsible for the actual heating control.
- Manual target changes made with the plus/minus controls remain active until the next change of the active schedule period. During vacation mode, they remain active until vacation mode is disabled. The schedule then takes over again. A Home Assistant restart ends an active manual target override; the schedule becomes active again.
- For Better Thermostat, the card displays its window status when Better Thermostat is configured with a window sensor. Better Thermostat itself handles stopping and resuming heating when the window opens and closes. For other climate entities, selected window sensors are displayed only; Room Heating does not pause those thermostats.

You can edit schedules, temperatures, and vacation mode on the card. Changes are applied only after you save them. Avoid running another automation that changes the target temperature of the same climate entity at the same time.

## Updating

1. Open **HACS → Integrations → Room Heating** and install the available update.
2. Wait for HACS to finish downloading, then restart Home Assistant.
3. Reload the dashboard. The fixed resource URL does not need to be changed after an update.
4. If the old card version is still displayed or you see “Custom element doesn't exist”, close all Home Assistant browser tabs and app windows, then open Home Assistant again. If needed, force a hard reload: **Ctrl+F5** or **Ctrl+Shift+R** on Windows/Linux, **Cmd+Shift+R** on macOS. In the Companion App, you can reset the frontend cache in **Settings**. See the [Home Assistant browser cache FAQ](https://www.home-assistant.io/faq/browser/).

You do not need to remove and re-add the integration or rooms for a normal update. Saved schedules and settings are retained.

## Version and license

HACS detects the latest published GitHub version from its release tag, for example `v1.0.5`. Changing the version in the integration's manifest alone does not publish a HACS update.

The [custom usage license](LICENSE) permits private, non-commercial use of the unmodified original version. Modifications, use of modified versions, and redistribution outside GitHub repository and fork features are not permitted. GitHub forks remain subject to GitHub's Terms of Service.
