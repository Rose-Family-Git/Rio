import assert from "node:assert/strict";
import test from "node:test";
import {
  PREVIEW_BAD_DATE,
  PREVIEW_STORAGE_KEY,
  calendarDaysUntil,
  gapLine,
  goalSplitPreview,
  parsePreviewClock,
  parsePreviewPayload,
  previewPayload,
  takePreview,
  weeksLine,
  weeksToRace,
  writePreview,
} from "./preview-800.ts";

test("goal splits reuse the 800 tool line for 2:00.0", () => {
  assert.deepEqual(goalSplitPreview(1200), {
    split200: "27.5",
    split400: "58.0",
    split600: "1:29.0",
    finish: "2:00.0",
  });
});

test("the gap names a faster, equal, or slower goal", () => {
  assert.equal(gapLine(1229, 1150), "You are aiming to drop 7.9 s.");
  assert.equal(gapLine(1200, 1200), "Your goal matches your current time.");
  assert.equal(gapLine(1150, 1180), "Your goal is slower than your current time.");
  assert.equal(gapLine(1200, 1150).includes("-"), false);
  assert.equal(gapLine(1200, 1200).includes("0.0"), false);
});

test("weeks across the November 2026 clock change stay at 2", () => {
  const previous = process.env.TZ;
  process.env.TZ = "America/Los_Angeles";
  try {
    const today = { year: 2026, month: 10, day: 25 };
    const race = { year: 2026, month: 11, day: 8 };
    assert.equal(calendarDaysUntil(today, race), 14);
    assert.equal(weeksToRace(today, "2026-11-08"), 2);
    const localDays = (new Date(2026, 10, 8).getTime() - new Date(2026, 9, 25).getTime()) / 86400000;
    assert.equal(Math.ceil(localDays / 7) === 3 || Math.ceil(localDays / 7) === 2, true);
  } finally {
    if (previous === undefined) delete process.env.TZ;
    else process.env.TZ = previous;
  }
});

test("race tomorrow is 1 week, and today or the past is rejected", () => {
  const today = { year: 2026, month: 12, day: 27 };
  assert.equal(weeksToRace(today, "2026-12-28"), 1);
  assert.equal(weeksLine(1), "1 week to race day");
  assert.equal(weeksLine(3), "3 weeks to race day");
  assert.equal(weeksToRace(today, "2026-12-27"), null);
  assert.equal(weeksToRace(today, "2026-12-26"), null);
  assert.equal(weeksToRace(today, "2026-02-31"), null);
  assert.equal(PREVIEW_BAD_DATE, "Pick a race date after today.");
});

test("invalid clocks are rejected", () => {
  assert.equal(parsePreviewClock("abc"), null);
  assert.equal(parsePreviewClock("1:29.9"), null);
  assert.equal(parsePreviewClock("4:10.1"), null);
  assert.equal(parsePreviewClock("2:02.9"), 1229);
  assert.equal(previewPayload("nope", "1:55.0", "2027-03-19"), null);
});

test("sessionStorage payload validation keeps version 1 clocks and a real date", () => {
  const payload = previewPayload("2:02.9", "1:58.0", "2027-03-19");
  assert.deepEqual(payload, { v: 1, current: "2:02.9", goal: "1:58.0", raceDate: "2027-03-19" });
  assert.deepEqual(parsePreviewPayload(JSON.stringify(payload)), payload);
  assert.equal(parsePreviewPayload("{"), null);
  assert.equal(parsePreviewPayload(JSON.stringify({ v: 2, current: "2:02.9", goal: "1:58.0", raceDate: "2027-03-19" })), null);
  assert.equal(parsePreviewPayload(JSON.stringify({ v: 1, current: "nope", goal: "1:58.0", raceDate: "2027-03-19" })), null);

  const store = new Map<string, string>();
  const storage = {
    getItem: (key: string) => store.get(key) ?? null,
    setItem: (key: string, value: string) => {
      store.set(key, value);
    },
    removeItem: (key: string) => {
      store.delete(key);
    },
  };
  assert.equal(writePreview(storage, payload!), true);
  assert.equal(store.get(PREVIEW_STORAGE_KEY)?.includes("2:02.9"), true);
  assert.deepEqual(takePreview(storage), payload);
  assert.equal(store.has(PREVIEW_STORAGE_KEY), false);
});
