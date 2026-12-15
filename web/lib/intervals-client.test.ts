import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { INTERVALS_CONNECTED } from "./activity-source.ts";
import {
  LINE_BUSY,
  LINE_CONNECTING,
  LINE_DOWN,
  LINE_NOT_CONNECTED,
  LINE_SPENT,
  LINE_SYNCING,
  POLL_FAST_MS,
  POLL_SLOW_MS,
  STATUS_FADE_MS,
  STRAVA_ONLY_WARNING,
  applyPoll,
  connectSnapshot,
  connectTarget,
  fadeMs,
  intervalsMessage,
  nextPollMs,
  readIntervalsStatus,
  readTestSync,
  statusLine,
  testSyncLabel,
} from "./intervals-status.ts";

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

test("status lines name each state, and test sync counts down from the server wait", () => {
  const off = { configured: true, connected: false, connecting: false, problem: "" };
  assert.equal(statusLine(off), LINE_NOT_CONNECTED);
  assert.equal(statusLine({ ...off, connecting: true }), LINE_CONNECTING);
  assert.equal(statusLine({ ...off, connected: true, sync: "syncing", problem: "" }), LINE_SYNCING);
  assert.equal(
    statusLine({ ...off, connected: true, sync: "synced", lastSync: "2026-06-01T12:00:00+00:00", problem: "" }),
    "Synced 2026-06-01 12:00 UTC.",
  );
  assert.equal(statusLine({ ...off, connected: true, problem: "" }), INTERVALS_CONNECTED);
  assert.equal(statusLine({ ...off, connected: true, sync: "paused", problem: "" }), LINE_BUSY);
  assert.equal(statusLine({ ...off, connected: true, sync: "error", problem: LINE_SPENT }), LINE_SPENT);
  assert.equal(statusLine({ ...off, configured: false, problem: LINE_DOWN }), "");
  const warned = connectSnapshot(200, {
    connected: true,
    strava_only: true,
    warning: `leak ${TOKEN}`,
    sync: "synced",
    last_sync: "2026-06-01T12:00:00+00:00",
    access_token: TOKEN,
  });
  assert.equal(warned.warning, STRAVA_ONLY_WARNING);
  assert.equal(warned.lastSync, "2026-06-01T12:00:00+00:00");
  assert.equal(statusLine({ ...off, connected: true, sync: "synced", lastSync: warned.lastSync, problem: "" }).startsWith("Synced "), true);
  assert.equal(JSON.stringify(warned).includes(TOKEN), false);
  const leaked = connectSnapshot(200, { connected: true, sync: "synced", last_sync: TOKEN, access_token: TOKEN });
  assert.equal(leaked.lastSync, undefined);
  assert.equal(JSON.stringify(leaked).includes(TOKEN), false);
  const closed = connectSnapshot(404, { sync: "syncing", warning: STRAVA_ONLY_WARNING, access_token: TOKEN });
  assert.equal(closed.configured, false);
  assert.equal(JSON.stringify(closed).includes("Intervals"), false);
  assert.equal(testSyncLabel(8), "Try again in 8s");
  assert.equal(testSyncLabel(0), "Test sync");
  const waiting = readTestSync(429, { detail: `leak ${TOKEN}`, wait: 8, access_token: TOKEN });
  assert.deepEqual(waiting, { ok: false, wait: 8, detail: "" });
  assert.equal(JSON.stringify(waiting).includes(TOKEN), false);
  assert.equal(readTestSync(429, { detail: LINE_SPENT }).detail, LINE_SPENT);
  assert.equal(nextPollMs("syncing", 4, false), POLL_FAST_MS);
  assert.equal(nextPollMs("connecting", 0, false), POLL_FAST_MS);
  assert.equal(nextPollMs("synced", 0, false), POLL_SLOW_MS);
  assert.equal(nextPollMs("connected", 1, false), null);
  assert.equal(nextPollMs("paused", 0, true), null);
  assert.equal(nextPollMs("closed", 0, false), null);
  assert.equal(POLL_FAST_MS, 5000);
  assert.equal(POLL_SLOW_MS, 15000);
  assert.equal(fadeMs(false), STATUS_FADE_MS);
  assert.equal(STATUS_FADE_MS <= 200, true);
  assert.equal(fadeMs(true), 0);
  const steady = connectSnapshot(200, { connected: true });
  assert.equal(applyPoll(steady, 0, null), steady);
  assert.equal(applyPoll(steady, 404, { detail: "Not Found", access_token: TOKEN }).configured, false);
});

test("the status fade is opacity only and stops when motion is reduced", () => {
  const css = fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), "../components/intervals-panel.css"), "utf8");
  const block = css.slice(css.indexOf("@keyframes rio-connect-fade"));
  assert.equal(block.includes("opacity: 0"), true);
  assert.equal(block.includes("opacity: 1"), true);
  assert.equal(block.includes("animation-duration: var(--rio-dur-fade)"), true);
  assert.equal(block.includes("transform"), false);
  assert.equal(block.includes("prefers-reduced-motion: reduce"), true);
  assert.equal(block.includes("animation: none"), true);
  const panel = fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), "../components/IntervalsPanel.tsx"), "utf8");
  assert.equal(panel.includes("ConnectStatus"), true);
  assert.equal(panel.includes("access_token"), false);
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
