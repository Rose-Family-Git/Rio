import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { GUIDE_CONNECT_INTERVALS, INTERVALS_CONNECT } from "./activity-source.ts";
import { STRAVA_ONLY_WARNING } from "./intervals-status.ts";
import {
  ERROR_TABLE,
  NOT_NOW_MS,
  NOT_NOW_PREFIX,
  PLAN_READY,
  TOKEN_INVALID,
  authorizeResult,
  errorAction,
  homeIntervalsCard,
  notNowHides,
  notNowKey,
  plainIntervalsError,
  readNotNow,
  rememberNotNow,
  tryAgainLabel,
} from "./intervals-errors.ts";

const TOKEN = "must-not-render";
const DAY = 24 * 60 * 60 * 1000;

const TABLE: readonly (readonly [string, string])[] = [
  ["Intervals.icu connect was cancelled.", "connect"],
  ["Intervals.icu connect expired.", "connect"],
  ["Intervals.icu could not be connected.", "connect"],
  ["Intervals.icu could not be saved.", "connect"],
  ["Intervals.icu is already connected.", "none"],
  ["Intervals.icu is not connected.", "connect"],
  ["Intervals.icu could not be disconnected.", "none"],
  ["Intervals.icu is busy.", "wait"],
  ["Intervals.icu could not be reached.", "connect"],
  ["Intervals.icu daily budget is spent.", "wait"],
  ["Intervals.icu could not be called.", "connect"],
  ["Intervals.icu is off.", "hide"],
  ["The server could not be reached.", "connect"],
  ["Sign in again.", "hide"],
  ["Not Found", "hide"],
  [TOKEN_INVALID, "reconnect"],
];

test("T10 the error table maps each known sentence", () => {
  assert.deepEqual(
    ERROR_TABLE.map((row) => [row.sentence, row.action]),
    TABLE,
  );
  for (const [sentence, action] of TABLE) {
    assert.equal(plainIntervalsError(sentence), sentence);
    assert.equal(errorAction(sentence), action);
    const failed = authorizeResult(400, { detail: sentence, access_token: TOKEN, refresh_token: TOKEN });
    assert.equal(failed.ok, false);
    if (!failed.ok) {
      assert.equal(failed.error, sentence);
      assert.equal(JSON.stringify(failed).includes(TOKEN), false);
    }
  }
  assert.equal(plainIntervalsError("Try again in 8s"), "Try again in 8s");
  assert.equal(errorAction("Try again in 8s"), "wait");
  assert.equal(tryAgainLabel(8), "Try again in 8s");
  assert.equal(plainIntervalsError(`bad ${TOKEN}`), "Intervals.icu could not be connected.");
  assert.equal(plainIntervalsError(`bad ${TOKEN}`).includes(TOKEN), false);
  const leaked = authorizeResult(400, {
    detail: `bad ${TOKEN}`,
    access_token: TOKEN,
    url: `https://intervals.icu/oauth/authorize?access_token=${TOKEN}`,
  });
  assert.deepEqual(leaked, { ok: false, error: "Intervals.icu could not be connected.", wait: 0 });
  const busy = authorizeResult(429, { detail: `leak ${TOKEN}`, wait: 8, access_token: TOKEN });
  assert.deepEqual(busy, { ok: false, error: "Intervals.icu is busy.", wait: 8 });
  const spent = authorizeResult(429, { detail: "Intervals.icu daily budget is spent.", wait: 8, access_token: TOKEN });
  assert.deepEqual(spent, { ok: false, error: "Intervals.icu daily budget is spent.", wait: 8 });
  assert.deepEqual(authorizeResult(0, { access_token: TOKEN }), {
    ok: false,
    error: "The server could not be reached.",
    wait: 0,
  });
  assert.deepEqual(authorizeResult(200, { url: "https://intervals.icu/oauth/authorize?state=test-state", access_token: TOKEN }), {
    ok: true,
    url: "https://intervals.icu/oauth/authorize?state=test-state",
  });
  const saved = homeIntervalsCard(503, { detail: `bad ${TOKEN}`, access_token: TOKEN }, false);
  assert.equal(saved.show, true);
  if (saved.show) {
    assert.equal(saved.mode, "connect");
    assert.equal(saved.error, "Intervals.icu could not be saved.");
    assert.equal(JSON.stringify(saved).includes(TOKEN), false);
  }
  const reconnect = homeIntervalsCard(
    200,
    { connected: true, status: "connected", detail: TOKEN_INVALID, access_token: TOKEN, refresh_token: TOKEN },
    true,
  );
  assert.equal(reconnect.show, true);
  if (reconnect.show) {
    assert.equal(reconnect.mode, "reconnect");
    assert.equal(reconnect.line, TOKEN_INVALID);
    assert.equal(reconnect.button, "Reconnect");
    assert.equal(JSON.stringify(reconnect).includes(TOKEN), false);
  }
  const fromStatus = homeIntervalsCard(200, { connected: true, status: TOKEN_INVALID, access_token: TOKEN }, false);
  assert.equal(fromStatus.show, true);
  if (fromStatus.show) assert.equal(fromStatus.mode, "reconnect");
  assert.deepEqual(homeIntervalsCard(404, { detail: "Not Found", access_token: TOKEN, strava_only: true }, false), { show: false });
  assert.deepEqual(homeIntervalsCard(401, { detail: "Sign in again.", refresh_token: TOKEN }, false), { show: false });
  assert.deepEqual(homeIntervalsCard(0, null, false), { show: false });
  const healthy = homeIntervalsCard(200, { connected: true, status: "connected", access_token: TOKEN }, false);
  assert.deepEqual(healthy, { show: false });
});

test("Not now hides the Intervals home card for 7 days", () => {
  const now = Date.parse("2026-06-15T00:00:00.000Z");
  assert.equal(NOT_NOW_MS, 7 * DAY);
  assert.equal(notNowHides(String(now - 6 * DAY), now), true);
  assert.equal(notNowHides(String(now - 7 * DAY + 1), now), true);
  assert.equal(notNowHides(String(now - 7 * DAY), now), false);
  assert.equal(notNowHides(String(now + DAY), now), false);
  assert.equal(notNowHides("soon", now), false);
  assert.equal(notNowHides(null, now), false);
  assert.equal(notNowKey("ada"), `${NOT_NOW_PREFIX}ada`);
  assert.equal(notNowKey("ada@example.com"), `${NOT_NOW_PREFIX}ada@example.com`);
  assert.equal(notNowKey("access_token"), "");
  assert.equal(notNowKey(""), "");
  const memory = new Map<string, string>();
  const storage = {
    getItem: (key: string) => memory.get(key) ?? null,
    setItem: (key: string, value: string) => {
      memory.set(key, value);
    },
  };
  assert.equal(rememberNotNow(storage, "ada@example.com", now), true);
  assert.equal(rememberNotNow(storage, "bea@example.com", now - 8 * DAY), true);
  assert.equal(storage.getItem(`${NOT_NOW_PREFIX}ada@example.com`), String(now));
  assert.equal(readNotNow(storage, "ada@example.com", now + 6 * DAY), true);
  assert.equal(readNotNow(storage, "ada@example.com", now + 7 * DAY), false);
  assert.equal(readNotNow(storage, "bea@example.com", now), false);
  assert.equal(JSON.stringify([...memory.entries()]).includes(TOKEN), false);
  assert.match(storage.getItem(`${NOT_NOW_PREFIX}ada@example.com`) || "", /^\d+$/);
  const hidden = homeIntervalsCard(200, { connected: false, status: "disconnected" }, true);
  assert.deepEqual(hidden, { show: false });
  const shown = homeIntervalsCard(200, { connected: false, status: "disconnected" }, false);
  assert.equal(shown.show, true);
  if (shown.show) {
    assert.equal(shown.mode, "connect");
    assert.equal(shown.heading, PLAN_READY);
    assert.equal(shown.line, GUIDE_CONNECT_INTERVALS);
    assert.equal(shown.button, INTERVALS_CONNECT);
  }
  const reconnect = homeIntervalsCard(200, { connected: true, status: "connected", detail: TOKEN_INVALID }, true);
  assert.equal(reconnect.show, true);
  if (reconnect.show) assert.equal(reconnect.mode, "reconnect");
});

test("a Strava-only status uses the existing warning", () => {
  const warned = homeIntervalsCard(
    200,
    {
      connected: true,
      status: "connected",
      strava_only: true,
      warning: `leak ${TOKEN}`,
      access_token: TOKEN,
    },
    false,
  );
  assert.equal(warned.show, true);
  if (warned.show) {
    assert.equal(warned.mode, "strava");
    assert.equal(warned.line, STRAVA_ONLY_WARNING);
    assert.equal(warned.button, "");
    assert.equal(JSON.stringify(warned).includes(TOKEN), false);
    assert.equal(JSON.stringify(warned).includes("leak"), false);
  }
  assert.deepEqual(
    homeIntervalsCard(200, { connected: true, strava_only: true, warning: STRAVA_ONLY_WARNING }, true),
    { show: false },
  );
  const disconnected = homeIntervalsCard(
    200,
    { connected: false, strava_only: true, warning: STRAVA_ONLY_WARNING, access_token: TOKEN },
    false,
  );
  assert.equal(disconnected.show, true);
  if (disconnected.show) {
    assert.equal(disconnected.mode, "connect");
    assert.equal(disconnected.line.includes(STRAVA_ONLY_WARNING), false);
  }
  assert.deepEqual(homeIntervalsCard(404, { strava_only: true, warning: STRAVA_ONLY_WARNING, access_token: TOKEN }, false), {
    show: false,
  });
});

test("the home card stays secondary and the closed guard keeps today's Strava offer", () => {
  const home = readFileSync(new URL("../components/HomeView.tsx", import.meta.url), "utf8");
  const card = readFileSync(new URL("../components/IntervalsHomeCard.tsx", import.meta.url), "utf8");
  const css = readFileSync(new URL("../components/intervals-home.css", import.meta.url), "utf8");
  const lib = readFileSync(new URL("./intervals-errors.ts", import.meta.url), "utf8");
  assert.match(home, /offer && !showIntervals \? <StravaOffer/);
  assert.match(home, /showIntervals \? <IntervalsHomeCard accountId=\{home\.athlete\.id\} \/> : null/);
  assert.match(home, /controlClass\(action, "workout", button\.tone === "race"\)/);
  assert.equal(card.includes("rio-primary"), false);
  assert.match(card, /rio-secondary/);
  assert.match(card, /localStorage/);
  assert.equal(card.includes("access_token"), false);
  assert.match(lib, /"\/intervals\/reconnect"/);
  assert.match(lib, /"\/intervals\/connect"/);
  assert.match(css, /font-size:\s*var\(--fs-24\)/);
  assert.match(css, /font-size:\s*var\(--fs-16\)/);
  assert.match(css, /min-height:\s*48px/);
  assert.equal(css.includes("rio-primary"), false);
  assert.equal(/\b(score|probability|readiness)\b/.test(card + css + lib), false);
});
