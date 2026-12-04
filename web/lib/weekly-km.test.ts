import assert from "node:assert/strict";
import test from "node:test";
import { parseWeeklyKm } from "./weekly-km.ts";

test("blank is unset, and a distance becomes kilometers", () => {
  assert.equal(parseWeeklyKm("", "km"), null);
  assert.equal(parseWeeklyKm("  ", "miles"), null);
  assert.equal(parseWeeklyKm("30", "km"), 30);
  assert.equal(parseWeeklyKm("30.5", "km"), 30.5);
  assert.equal(parseWeeklyKm("1", "km"), 1);
  assert.equal(parseWeeklyKm("200", "km"), 200);
  assert.equal(parseWeeklyKm("20", "miles"), Math.round(20 * 1.609344 * 10) / 10);
  assert.deepEqual(parseWeeklyKm("0.5", "km"), { error: "Enter a weekly distance between 1 and 200 km." });
  assert.deepEqual(parseWeeklyKm("201", "km"), { error: "Enter a weekly distance between 1 and 200 km." });
  assert.deepEqual(parseWeeklyKm("30.55", "km"), { error: "Enter a weekly distance between 1 and 200 km." });
  assert.deepEqual(parseWeeklyKm("125", "miles"), { error: "Enter a weekly distance between 1 and 124 mi." });
  assert.deepEqual(parseWeeklyKm("0", "miles"), { error: "Enter a weekly distance between 1 and 124 mi." });
});
