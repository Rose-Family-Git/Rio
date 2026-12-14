import assert from "node:assert/strict";
import test from "node:test";
import {
  GAP_BY_REASON,
  KEEP_MY_PLAN,
  SPLITS_ORDER,
  SPLITS_PARTIAL,
  SWAP_WHY,
  gapLineFromAdjustment,
  keepBody,
  keepOffered,
  raceAdjustBody,
  readRaceSplits,
  swapWhyLine,
} from "./race-vs-plan.ts";

test("blank splits stay off the request and a partial set is refused", () => {
  assert.deepEqual(readRaceSplits(["", " ", "", ""]), { splits: null });
  assert.deepEqual(readRaceSplits(["27.5", "", "", ""]), { error: SPLITS_PARTIAL });
});

test("four increasing splits keep the clocks that were typed", () => {
  const read = readRaceSplits(["27.5", "58.0", "1:29.0", "2:01.4"]);
  assert.deepEqual(read, { splits: ["27.5", "58.0", "1:29.0", "2:01.4"] });
  if (!("splits" in read) || read.splits == null) return;
  const body = raceAdjustBody("2026-11-21", "2:01.40", read.splits);
  assert.deepEqual(Object.keys(body).sort(), ["date", "splits", "time"]);
  assert.equal(JSON.stringify(body).includes("score"), false);
  assert.equal(JSON.stringify(body).includes("probability"), false);
  assert.equal(JSON.stringify(body).includes("readiness"), false);
});

test("splits that do not increase are refused", () => {
  assert.deepEqual(readRaceSplits(["58.0", "27.5", "1:29.0", "2:01.4"]), { error: SPLITS_ORDER });
  assert.equal("error" in readRaceSplits(["nope", "58.0", "1:29.0", "2:01.4"]), true);
  assert.equal("error" in readRaceSplits(["1:75", "58.0", "1:29.0", "2:01.4"]), true);
});

test("the gap line uses response clocks, then a gap_line, then the reason", () => {
  const clocks = gapLineFromAdjustment({
    reason_code: "race_adjust_swapped",
    gaps: [{ meters: 200, typed_clock: "28.4", model_clock: "27.5", mark: "not_hitting" }],
  });
  assert.equal(clocks, "200 m 28.4 versus plan 27.5.");
  assert.equal(clocks.includes("not_hitting"), false);
  assert.equal(gapLineFromAdjustment({ gap_line: "  200 m was 28.4.  " }), "200 m was 28.4.");
  assert.equal(gapLineFromAdjustment({ reason_code: "race_adjust_held" }), GAP_BY_REASON.race_adjust_held);
  assert.equal(gapLineFromAdjustment({ reason_code: "race_adjust_time_only" }), GAP_BY_REASON.race_adjust_time_only);
  assert.equal(gapLineFromAdjustment({}), "");
  assert.equal(gapLineFromAdjustment({ score: 1 }), "");
});

test("Keep my plan is the response string, and the swap why line is that code only", () => {
  assert.equal(keepOffered({ keep: KEEP_MY_PLAN }), true);
  assert.equal(keepOffered({ keep: true }), false);
  assert.equal(keepOffered({ keep: null }), false);
  assert.deepEqual(keepBody(), { keep: KEEP_MY_PLAN });
  assert.equal(swapWhyLine(["phase_4", "race_adjust_swapped"]), SWAP_WHY);
  assert.equal(swapWhyLine(["phase_4"]), "");
  assert.equal(swapWhyLine(undefined), "");
});
