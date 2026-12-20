import assert from "node:assert/strict";
import test from "node:test";
import { familyName, hubActivityId, readLine } from "./classification-read.ts";

test("plain family names and the unsure line", () => {
  assert.equal(familyName("aerobic"), "Easy run");
  assert.equal(familyName("threshold"), "Threshold cruise");
  assert.equal(familyName("aerobic_power"), "Aerobic power reps");
  assert.equal(familyName("speed_endurance"), "Speed endurance");
  assert.equal(readLine({ family: "threshold" }), "Read as: Threshold cruise");
  assert.equal(readLine({ family: "unsure" }), "Not sure yet — check laps");
  assert.equal(readLine(null), "");
  assert.equal(readLine({}), "");
  assert.equal(hubActivityId("intervals-reps1"), "reps1");
});
