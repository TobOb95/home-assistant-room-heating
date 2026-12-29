// Browser regression tests for the dashboard card.
// Setup: npm install --no-save playwright && npx playwright install chromium
// Run: node --test tests/test_card_ui.cjs
// Set CHROMIUM_PATH to use an existing Chromium executable.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { chromium } = require("playwright");

test("HA state updates preserve the open schedule editor and unsaved input", async () => {
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH || undefined,
    args: ["--no-sandbox"],
  });
  try {
    const page = await browser.newPage();
    await page.addScriptTag({
      path: path.join(__dirname, "../custom_components/room_heating/www/room-heating-card.js"),
    });

    const result = await page.evaluate(async () => {
      const room = "sensor.room_heating";
      const climate = "climate.bedroom";
      const calls = [];
      const period = {start: "06:00", end: "08:00", temperature: 21, enabled: true};
      const makeHass = (temperature = 18, settings = {}) => ({
        states: {
          [room]: {state: "18", attributes: {
            entry_id: "room-id", room_name: "Schlafzimmer", climate_entity: climate,
            schedule: {"0": [period]}, holiday_schedule: {"0": [{...period, start: "07:00"}]},
            comfort_temperature: 21, eco_temperature: 17, vacation_temperature: 16,
            schedule_status: "eco", ...settings,
          }},
          [climate]: {state: "heat", attributes: {temperature: 18, current_temperature: temperature, hvac_action: "idle"}},
        },
        callService: async (...args) => { calls.push(args); },
      });

      const card = document.createElement("room-heating-scheduler-card");
      document.body.append(card);
      card.setConfig({entity: room});
      card.hass = makeHass();
      const root = card.shadowRoot;
      root.querySelector("details").open = true;
      const start = root.querySelector(".start");
      start.focus();

      // An unrelated HA update must not detach the native input node.
      card.hass = makeHass();
      const unchanged = root.querySelector(".start") === start && start.isConnected;
      const stillFocused = root.activeElement === start;
      const groupOpen = root.querySelector("details").open;

      // A real temperature update must refresh the visible status without
      // replacing the editing control, even before a change event is emitted.
      card.hass = makeHass(18.5);
      const liveUpdated = root.querySelector(".hero-temp strong").textContent.includes("18,5");
      const livePreserved = root.querySelector(".start") === start;

      // Update the native value and emulate its input event.
      const currentStart = root.querySelector(".start");
      currentStart.value = "06:30";
      currentStart.dispatchEvent(new Event("input", {bubbles: true}));
      const comfort = root.getElementById("comfort");
      comfort.value = "22";
      comfort.dispatchEvent(new Event("input", {bubbles: true}));
      // A new server-side value cannot overwrite unsaved user input.
      card.hass = makeHass(19, {comfort_temperature: 20});
      const dirtyPreserved = root.querySelector(".start") === currentStart &&
        currentStart.value === "06:30" && root.getElementById("comfort") === comfort &&
        comfort.value === "22" && !root.getElementById("save").disabled;
      await card._save();
      const saved = calls.find(([domain, service]) => domain === "room_heating" && service === "set_settings")?.[2];

      // Once editing ends the card must accept external schedule changes.
      card.hass = makeHass(19, {schedule: {"0": [{...period, start: "06:45"}]}});
      const externalSynced = root.querySelector(".start").value === "06:45";

      // The holiday editor must keep its own node intact too.
      const selector = root.getElementById("plan-mode");
      selector.value = "holiday";
      selector.dispatchEvent(new Event("change", {bubbles: true}));
      root.querySelector("details").open = true;
      const holiday = root.querySelector(".start");
      holiday.focus();
      card.hass = makeHass(19.5, {schedule: {"0": [{...period, start: "06:45"}]}});
      const holidayPreserved = root.querySelector(".start") === holiday &&
        holiday.value === "07:00" && root.activeElement === holiday;

      return {unchanged, stillFocused, groupOpen, liveUpdated, livePreserved, dirtyPreserved,
        savedStart: saved?.schedule?.["0"]?.[0]?.start, savedComfort: saved?.comfort_temperature,
        externalSynced, holidayPreserved};
    });
    assert.deepEqual(result, {
      unchanged: true, stillFocused: true, groupOpen: true, liveUpdated: true, livePreserved: true,
      dirtyPreserved: true, savedStart: "06:30", savedComfort: 22,
      externalSynced: true, holidayPreserved: true,
    });
  } finally {
    await browser.close();
  }
});
