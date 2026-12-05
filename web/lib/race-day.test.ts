import assert from "node:assert/strict";
import test from "node:test";
import { raceDayButton, raceSplitTables } from "./race-day.ts";
import type { RaceSplits } from "./types.ts";

const goal: RaceSplits = {
  split_meters: [200, 400, 600, 800],
  seconds: ["27.5", "58.0", "89.0", "120.0"],
  clocks: ["27.5", "58.0", "1:29.0", "2:00.0"],
  line: "27.5 / 58.0 / 1:29.0 / 2:00.0",
  go_out_seconds: "58.0",
  close_seconds: "62.0",
  call: "Go out in 58.0, close in 62.0.",
  basis_seconds: "120.0",
  race_meters: 800,
  reason_codes: ["pace_race_split_goal"],
  ontology_version: "rio/v0.3",
};

const earlier: RaceSplits = {
  ...goal,
  clocks: ["29.0", "61.0", "1:33.0", "2:06.0"],
  line: "29.0 / 61.0 / 1:33.0 / 2:06.0",
  call: "Go out in 61.0, close in 65.0.",
};

test("the home button is gold on race day and orange otherwise", () => {
  assert.deepEqual(raceDayButton(true, "rr_800_r0_x1"), { label: "Today's Race!", tone: "race" });
  assert.deepEqual(raceDayButton(true, "aer_8000_r0_x1", goal), { label: "Today's Race!", tone: "race" });
  assert.deepEqual(raceDayButton(true, "aer_8000_r0_x1"), { label: "Today's workout", tone: "workout" });
  assert.deepEqual(raceDayButton(false, "rr_800_r0_x1"), { label: "Next workout", tone: "workout" });
  assert.deepEqual(raceDayButton(false, "se_400_r90_x6"), { label: "Next workout", tone: "workout" });
});

test("race splits collapse to one table on race day and stay apart before it", () => {
  const same = raceSplitTables(goal, { ...goal });
  assert.equal(same.length, 1);
  assert.equal(same[0].caption, "Splits");
  assert.deepEqual(
    same[0].marks.map((mark) => `${mark.label} ${mark.clock}`),
    ["200 27.5", "400 58.0", "600 1:29.0", "Finish 2:00.0"],
  );
  assert.equal(same[0].call, "Go out in 58.0, close in 62.0.");

  const apart = raceSplitTables(goal, earlier);
  assert.deepEqual(
    apart.map((table) => table.caption),
    ["Goal", "Today's 800"],
  );
  assert.equal(apart[1].call, "Go out in 61.0, close in 65.0.");
  assert.equal(raceSplitTables(null, null).length, 0);
});
