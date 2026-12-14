import assert from "node:assert/strict";
import test from "node:test";
import {
  canAddRace,
  canPlaceRace,
  goalRaceDate,
  raceBody,
  raceTimeOpen,
  raceTimeText,
  readRaces,
  storedRaceTime,
} from "./calendar-race.ts";

const speed = { date: "2026-11-10", inMonth: true, templateId: "se_400_r90_x6" };
const goal = "2026-11-21";

test("a smaller race is under 800 m and the goal date is not a place for one", () => {
  assert.equal(canAddRace(speed, [], goal), true);
  assert.equal(canAddRace({ ...speed, inMonth: false }, [], goal), false);
  assert.equal(canAddRace({ ...speed, templateId: "" }, [], goal), false);
  assert.equal(canAddRace({ date: goal, inMonth: true, templateId: "rr_800_r0_x1" }, [], goal), false);
  assert.equal(canAddRace({ ...speed, templateId: "rr_400_r0_x1" }, [], goal), false);
  const races = readRaces([
    { id: "r1", date: "2026-11-10", meters: 400, name: "Club 400", displaced: { template_id: "se_400_r90_x6" } },
    { id: "", date: "2026-11-12", meters: 200 },
    { id: "r2", date: "2026-11-12", meters: 800 },
  ]);
  assert.deepEqual(races, [{ id: "r1", date: "2026-11-10", meters: 400, name: "Club 400" }]);
  assert.equal(canAddRace(speed, races, goal), false);
  assert.equal(canPlaceRace({ date: "2026-11-12", inMonth: true, templateId: "aer_8000_r0_x1" }, races, goal, "2026-11-10"), true);
  assert.equal(canPlaceRace(speed, races, goal, "2026-11-10"), false);
  assert.equal(canPlaceRace({ date: goal, inMonth: true, templateId: "rr_800_r0_x1" }, races, goal, "2026-11-10"), false);
  assert.deepEqual(raceBody(400, " Club 400 "), { meters: 400, name: "Club 400" });
  assert.deepEqual(raceBody(400, "  "), { meters: 400 });
  assert.deepEqual(raceBody(800, "Club"), { error: "A smaller race is under 800 m." });
  assert.deepEqual(raceBody(400, "nope!"), { error: "Enter a name of up to 40 characters." });
});

test("the time form opens on the race day and the recap clock is the saved 800", () => {
  assert.equal(goalRaceDate([{ date: goal, template_id: "rr_800_r0_x1" }], goal), goal);
  assert.equal(raceTimeOpen("2026-11-20", goal), false);
  assert.equal(raceTimeOpen(goal, goal), true);
  assert.equal(raceTimeOpen("2026-11-22", goal), true);
  assert.equal(raceTimeOpen("", goal), false);
  const row = {
    template_id: "rr_800_r0_x1",
    text: "2:05.00",
    kind: "race",
    source: "rio",
    committed: true,
  };
  assert.equal(storedRaceTime({ [goal]: row }, goal), "2:05.00");
  assert.equal(storedRaceTime({ [goal]: { ...row, unconfirmed: true } }, goal), null);
  assert.equal(storedRaceTime({ [goal]: { ...row, source: "strava" } }, goal), null);
  assert.equal(storedRaceTime({ [goal]: { ...row, source: "strava_derived", kind: "run" } }, goal), null);
  assert.equal(storedRaceTime({ [goal]: { template_id: "rr_800_r0_x1", text: "2:05.00" } }, goal), null);
  assert.equal(raceTimeText("205").text, "2:05.00");
  assert.equal(raceTimeText("nope").error, "Enter a time like 2:02.00.");
  assert.match(raceTimeText("1:20.00").error || "", /between/);
});
