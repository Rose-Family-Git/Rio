import assert from "node:assert/strict";
import test from "node:test";
import {
  SEASON_START_REASON,
  calendarDate,
  isCalendarDate,
  phaseLengths,
  phaseLengthsLabel,
  seasonLengthWeeks,
  seasonStartSundays,
  weekdayName,
} from "./season-start.ts";

const LENGTHS: Record<number, number[]> = {
  24: [5, 3, 3, 3, 3, 3, 2, 2],
  16: [4, 3, 3, 1, 1, 1, 1, 2],
  8: [1, 1, 1, 1, 1, 1, 1, 1],
  47: [10, 9, 9, 9, 3, 3, 2, 2],
  23: [4, 3, 3, 3, 3, 3, 2, 2],
  17: [4, 3, 3, 2, 1, 1, 1, 2],
  9: [1, 1, 1, 1, 1, 1, 1, 2],
  6: [0, 0, 0, 0, 0, 2, 2, 2],
  2: [0, 0, 0, 0, 0, 0, 0, 2],
  1: [0, 0, 0, 0, 0, 0, 0, 1],
  0: [0, 0, 0, 0, 0, 0, 0, 0],
};

function addDays(iso: string, days: number): string {
  const date = calendarDate(iso);
  if (!date) throw new Error(iso);
  date.setUTCDate(date.getUTCDate() + days);
  const year = date.getUTCFullYear();
  const month = String(date.getUTCMonth() + 1).padStart(2, "0");
  const day = String(date.getUTCDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

test("phase lengths match the season table for 24, 16, and 8", () => {
  for (const [weeks, lengths] of Object.entries(LENGTHS)) {
    assert.deepEqual(phaseLengths(Number(weeks)), lengths);
    assert.equal(
      lengths.reduce((total, count) => total + count, 0),
      Number(weeks),
    );
  }
  assert.equal(phaseLengthsLabel(LENGTHS[24]), "Phase lengths 5, 3, 3, 3, 3, 3, 2, 2.");
});

test("any race date gives three Sunday starts", () => {
  let race = "2020-01-01";
  for (let offset = 0; offset < 800; offset += 1) {
    const options = seasonStartSundays(race);
    assert.deepEqual(
      options.map((item) => item.weeks),
      [24, 16, 8],
    );
    assert.equal(new Set(options.map((item) => item.startDate)).size, 3);
    for (const item of options) {
      assert.equal(item.reasonCode, SEASON_START_REASON);
      assert.equal(item.goalDate, race);
      assert.equal(weekdayName(item.startDate), "Sunday");
      assert.equal(seasonLengthWeeks(item.startDate, race), item.weeks);
      assert.deepEqual(item.phaseLengths, phaseLengths(item.weeks));
      assert.deepEqual(item.phaseLengths, LENGTHS[item.weeks]);
      assert.equal("probability" in item, false);
      assert.equal("readiness" in item, false);
      assert.equal("score" in item, false);
    }
    race = addDays(race, 1);
  }
  const leap = seasonStartSundays("2024-02-29");
  assert.equal(leap.length, 3);
  assert.equal(weekdayName(leap[0].startDate), "Sunday");
  const known = seasonStartSundays("2027-03-20");
  assert.deepEqual(
    known.map((item) => item.startDate),
    ["2026-10-04", "2026-11-29", "2027-01-24"],
  );
  assert.equal(seasonStartSundays("0001-06-17")[0].startDate > "0001-01-01", true);
});

test("one race week shares one Sunday", () => {
  const first = seasonStartSundays("2026-06-07").map((item) => item.startDate);
  for (let offset = 1; offset < 7; offset += 1) {
    const later = seasonStartSundays(addDays("2026-06-07", offset)).map((item) => item.startDate);
    assert.deepEqual(later, first);
  }
});

test("a date that cannot hold the Sundays is refused", () => {
  assert.equal(isCalendarDate("2023-02-29"), false);
  assert.throws(() => seasonStartSundays("2023-02-29"), /goal_date/);
  assert.throws(() => seasonStartSundays("0001-01-01"), /calendar date/);
  assert.throws(() => seasonLengthWeeks("2026-06-08", "2026-06-07"), /goal_date is before start_date/);
});
