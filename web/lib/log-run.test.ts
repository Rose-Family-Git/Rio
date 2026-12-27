import assert from "node:assert/strict";
import test from "node:test";
import {
  DATE_ERROR,
  DISTANCE_ERROR,
  DISTANCE_LABEL_KM,
  DISTANCE_LABEL_MILES,
  ELAPSED_ERROR,
  ELAPSED_LABEL,
  HR_ERROR,
  HR_HINT,
  LOG_RUN_TITLE,
  REP_ERROR,
  REPS_HINT,
  REPS_LIST_ERROR,
  distanceLabel,
  joinRepRows,
  logRunBody,
  parseDistanceMeters,
  splitRepPaste,
} from "./log-run.ts";

const day = {
  date: "2026-11-11",
  distance: "5000",
  elapsed: "1500",
  heart: "",
  reps: "",
};

test("the log form uses the manual-run sentences and leaves heart rate optional", () => {
  assert.equal(LOG_RUN_TITLE, "Log a run");
  assert.equal(DATE_ERROR, "Enter the run date as YYYY-MM-DD.");
  assert.equal(DISTANCE_ERROR, "Enter a distance, like 3 mi, 5k, 800m, or meters.");
  assert.equal(ELAPSED_ERROR, "Enter the time as mm:ss, like 25:00.");
  assert.equal(HR_ERROR, "Enter an average heart rate between 30 and 230.");
  assert.equal(REP_ERROR, "Enter each rep time as mm:ss.");
  assert.equal(REPS_LIST_ERROR, "Enter rep times as a list of at most 32 seconds.");
  assert.equal(HR_HINT, "Optional.");
  assert.equal(REPS_HINT, "Optional. Enter each rep time as mm:ss.");
  assert.equal(distanceLabel("miles"), DISTANCE_LABEL_MILES);
  assert.equal(distanceLabel("km"), DISTANCE_LABEL_KM);
  assert.equal(ELAPSED_LABEL, "Time (mm:ss)");
});

test("distance units convert to meters and a bare number stays meters", () => {
  assert.equal(parseDistanceMeters("3 mi"), 4828);
  assert.equal(parseDistanceMeters("800m"), 800);
  assert.equal(parseDistanceMeters("0.8 km"), 800);
  assert.equal(parseDistanceMeters("5k"), 5000);
  assert.equal(parseDistanceMeters("5000"), 5000);
  assert.equal(parseDistanceMeters("nope"), null);
});

test("a blank heart rate is left off the body", () => {
  const parsed = logRunBody(day);
  assert.equal(parsed.ok, true);
  if (!parsed.ok) return;
  assert.deepEqual(Object.keys(parsed.body).sort(), ["date", "distance_m", "elapsed_seconds"]);
  assert.equal("average_hr" in parsed.body, false);
  assert.equal("score" in parsed.body, false);
  assert.equal("probability" in parsed.body, false);
  assert.equal("readiness" in parsed.body, false);
});

test("a typed heart rate is sent only when it is inside 30 to 230", () => {
  const low = logRunBody({ ...day, heart: "30" });
  assert.equal(low.ok, true);
  if (low.ok) assert.equal(low.body.average_hr, 30);
  const high = logRunBody({ ...day, heart: "230" });
  assert.equal(high.ok, true);
  if (high.ok) assert.equal(high.body.average_hr, 230);
  const under = logRunBody({ ...day, heart: "29" });
  assert.deepEqual(under, { ok: false, error: HR_ERROR });
  const over = logRunBody({ ...day, heart: "231" });
  assert.deepEqual(over, { ok: false, error: HR_ERROR });
  const words = logRunBody({ ...day, heart: "high" });
  assert.deepEqual(words, { ok: false, error: HR_ERROR });
});

test("date, distance, elapsed, and rep times use the route sentences", () => {
  assert.deepEqual(logRunBody({ ...day, date: "11/11/2026" }), { ok: false, error: DATE_ERROR });
  assert.deepEqual(logRunBody({ ...day, date: "2026-02-31" }), { ok: false, error: DATE_ERROR });
  assert.deepEqual(logRunBody({ ...day, distance: "" }), { ok: false, error: DISTANCE_ERROR });
  assert.deepEqual(logRunBody({ ...day, distance: "0" }), { ok: false, error: DISTANCE_ERROR });
  assert.deepEqual(logRunBody({ ...day, elapsed: "" }), { ok: false, error: ELAPSED_ERROR });
  const rounded = logRunBody({ ...day, elapsed: "1.5" });
  assert.equal(rounded.ok, true);
  if (rounded.ok) assert.equal(rounded.body.elapsed_seconds, 2);
  const clock = logRunBody({ ...day, elapsed: "25:00", reps: "1:30 91s" });
  assert.equal(clock.ok, true);
  if (clock.ok) {
    assert.equal(clock.body.elapsed_seconds, 1500);
    assert.deepEqual(clock.body.rep_times, [90, 91]);
  }
  const units = logRunBody({ ...day, distance: "3 mi", elapsed: "1:02:03" });
  assert.equal(units.ok, true);
  if (units.ok) {
    assert.equal(units.body.distance_m, 4828);
    assert.equal(units.body.elapsed_seconds, 3723);
  }
  const half = logRunBody({ ...day, elapsed: "2:03.5" });
  assert.equal(half.ok, true);
  if (half.ok) assert.equal(half.body.elapsed_seconds, 124);
  const reps = logRunBody({ ...day, reps: "90, 91" });
  assert.equal(reps.ok, true);
  if (reps.ok) assert.deepEqual(reps.body.rep_times, [90, 91]);
  assert.deepEqual(logRunBody({ ...day, reps: "fast" }), { ok: false, error: REP_ERROR });
  assert.deepEqual(logRunBody({ ...day, reps: Array(33).fill("90").join(" ") }), { ok: false, error: REPS_LIST_ERROR });
});

test("rep rows join in order and skip empty boxes", () => {
  assert.equal(joinRepRows(["1:30", "", "91"]), "1:30 91");
  assert.equal(joinRepRows(["", "  "]), "");
  const parsed = logRunBody({ ...day, reps: joinRepRows(["90", "", "91"]) });
  assert.equal(parsed.ok, true);
  if (parsed.ok) assert.deepEqual(parsed.body.rep_times, [90, 91]);
  assert.deepEqual(splitRepPaste("90, 91 92"), ["90", "91", "92"]);
});
