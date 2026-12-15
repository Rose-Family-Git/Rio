import assert from "node:assert/strict";
import test from "node:test";
import { STRAVA_ONLY_WARNING, connectTarget, intervalsMessage, readIntervalsStatus } from "./intervals-status.ts";

const TOKEN = "must-not-render";

test("a 404 probe is the closed guard and drops a token in the body", () => {
  assert.deepEqual(readIntervalsStatus(404, { detail: "Not Found", access_token: TOKEN }), { configured: false });
  assert.deepEqual(readIntervalsStatus(401, { detail: "Sign in again.", refresh_token: TOKEN }), { configured: false });
  assert.deepEqual(readIntervalsStatus(0, null), { configured: false });
});

test("an open status keeps connected and never the token fields", () => {
  const open = readIntervalsStatus(200, {
    connected: true,
    athlete_id: "athlete-1",
    scope: "ACTIVITY:READ",
    status: "connected",
    access_token: TOKEN,
    refresh_token: TOKEN,
  });
  assert.deepEqual(open, { configured: true, connected: true, problem: "" });
  assert.equal(JSON.stringify(open).includes(TOKEN), false);
  assert.deepEqual(readIntervalsStatus(200, { connected: false, access_token: TOKEN }), {
    configured: true,
    connected: false,
    problem: "",
  });
  const saved = readIntervalsStatus(503, { detail: "Intervals.icu could not be saved.", access_token: TOKEN });
  assert.equal(saved.configured, true);
  assert.equal(saved.problem, "Intervals.icu could not be saved.");
  assert.equal(JSON.stringify(saved).includes(TOKEN), false);
  const leaked = readIntervalsStatus(500, { detail: `bad ${TOKEN}` });
  assert.equal(leaked.problem, "Intervals.icu could not be saved.");
  assert.equal(leaked.problem.includes(TOKEN), false);
});

test("a Strava-only hub status keeps the warning and a closed guard drops it", () => {
  const warned = readIntervalsStatus(200, {
    connected: true,
    athlete_id: "athlete-1",
    scope: "ACTIVITY:READ",
    status: "connected",
    strava_only: true,
    warning: `leak ${TOKEN}`,
    access_token: TOKEN,
  });
  assert.equal(warned.configured, true);
  assert.equal(warned.connected, true);
  assert.equal(warned.stravaOnly, true);
  assert.equal(warned.warning, STRAVA_ONLY_WARNING);
  assert.equal(JSON.stringify(warned).includes(TOKEN), false);
  const closed = readIntervalsStatus(404, { strava_only: true, warning: STRAVA_ONLY_WARNING, access_token: TOKEN });
  assert.deepEqual(closed, { configured: false });
  assert.equal(JSON.stringify(closed).includes("Strava"), false);
  assert.equal(JSON.stringify(closed).includes("Intervals"), false);
});

test("the authorize URL is https and a token in it is refused", () => {
  assert.equal(connectTarget({ url: "https://intervals.icu/oauth/authorize?state=test-state" }), "https://intervals.icu/oauth/authorize?state=test-state");
  assert.equal(connectTarget({ url: `https://intervals.icu/oauth/authorize?access_token=${TOKEN}` }), "");
  assert.equal(connectTarget({ url: "http://intervals.icu/oauth/authorize" }), "");
  assert.equal(connectTarget({ url: "https://intervals.icu/cb?code_verifier=abc" }), "");
  assert.equal(connectTarget({}), "");
  assert.equal(intervalsMessage(`leak ${TOKEN}`, "Intervals.icu could not be connected."), "Intervals.icu could not be connected.");
  assert.equal(
    intervalsMessage("Intervals.icu is already connected.", "Intervals.icu could not be connected."),
    "Intervals.icu is already connected.",
  );
});
