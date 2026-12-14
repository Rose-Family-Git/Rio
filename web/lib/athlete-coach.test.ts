import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  coachName,
  exerciseStatus,
  exercisesFrom,
  fromCoachHeading,
  goalRaceLabel,
  raceAddedLabel,
  raceChipLabel,
  readExercises,
  readPlanRaces,
  setByLabel,
  shareFooter,
  stripText,
} from "./athlete-coach.ts";

const coach = "Coach Kim";

test("a lock with a coach name is Set by, and nothing else is", () => {
  assert.equal(setByLabel(coach, ["phase_4", "coach_session_locked"]), "Set by Coach Kim");
  assert.equal(setByLabel("", ["coach_session_locked"]), null);
  assert.equal(setByLabel(coach, ["phase_4"]), null);
  assert.equal(setByLabel(coach, undefined), null);
  assert.equal(coachName(null), "");
  assert.equal(coachName({ membership: null }), "");
  assert.equal(coachName({ membership: { coach_name: " Coach Kim " } }), "Coach Kim");
});

test("a coach race is added by the coach, and an athlete race is not", () => {
  const races = readPlanRaces([
    { id: "r1", date: "2026-11-12", meters: 200, name: "Dual 200", coach_event_id: "evt-1" },
    { id: "r2", date: "2026-11-11", meters: 400, name: "Club 400" },
    { id: "r3", date: "2026-11-21", meters: 800, name: "Goal" },
  ]);
  assert.equal(races.length, 2);
  assert.equal(raceAddedLabel(coach, races[0]), "Race day · added by Coach Kim");
  assert.equal(raceAddedLabel(coach, races[1]), null);
  assert.equal(raceAddedLabel("", races[0]), null);
  assert.equal(raceChipLabel({ templateId: "rr_200_r0_x1", race: races[0] }), "Dual 200");
  assert.equal(raceChipLabel({ templateId: "rr_400_r0_x1", race: races[1] }), "Club 400");
  assert.equal(raceChipLabel({ templateId: "rr_400_r0_x1", race: null }), "400 m");
  assert.equal(raceChipLabel({ templateId: "se_400_r90_x6", race: null }), null);
  assert.equal(stripText("se_400_r90_x6", null), "6 × 400 m");
  assert.equal(stripText("", null), "Rest");
});

test("the goal label uses the template name when the plan has no race name", () => {
  assert.equal(goalRaceLabel("rr_800_r0_x1", ""), "Goal race · 800 m race");
  assert.equal(goalRaceLabel("rr_800_r0_x1", "Club Final"), "Goal race · Club Final");
  assert.equal(goalRaceLabel("se_400_r90_x6", "Club Final"), null);
  assert.equal(raceChipLabel({ templateId: "rr_800_r0_x1", race: null }), "Goal race · 800 m race");
});

test("the share footer follows the stored flags", () => {
  assert.equal(shareFooter(coach, { results: true, health: false }), "Shared with Coach Kim: plan, results.");
  assert.equal(shareFooter(coach, { results: false, health: false }), "Shared with Coach Kim: plan.");
  assert.equal(
    shareFooter(coach, { results: true, health: true }),
    "Shared with Coach Kim: plan, results, heart rate, injuries, and recovery routines.",
  );
  assert.equal(
    shareFooter(coach, { results: false, health: true }),
    "Shared with Coach Kim: plan, heart rate, injuries, and recovery routines.",
  );
  assert.equal(shareFooter("", { results: true }), null);
  assert.equal(shareFooter(coach, null), null);
  assert.equal(fromCoachHeading(coach), "From Coach Kim");
  assert.equal(fromCoachHeading("  "), null);
});

test("a tick is a log, and a passed day stays not done", () => {
  assert.equal(exerciseStatus("2026-11-10", "2026-11-10", false), "open");
  assert.equal(exerciseStatus("2026-11-10", "2026-11-11", false), "open");
  assert.equal(exerciseStatus("2026-11-10", "2026-11-03", false), "not_done");
  assert.equal(exerciseStatus("2026-11-10", "2026-11-03", true), "logged");
  const rows = readExercises([
    { id: "ex-1", placed_on: "2026-11-10", exercise_id: "se_400_r90_x2", logged: false },
    { id: "ex-2", placed_on: "2026-11-03", exercise_id: "se_200_r60_x4", score: 1 },
    { id: "", placed_on: "2026-11-10", exercise_id: "se_200_r60_x4" },
  ]);
  assert.deepEqual(rows, [{ id: "ex-1", placedOn: "2026-11-10", exerciseId: "se_400_r90_x2", logged: false }]);
  assert.deepEqual(exercisesFrom({ exercises: rows.map((row) => ({ id: row.id, placed_on: row.placedOn, exercise_id: row.exerciseId })) }), [
    { id: "ex-1", placedOn: "2026-11-10", exerciseId: "se_400_r90_x2", logged: false },
  ]);
  assert.deepEqual(exercisesFrom({ teams: [], membership: null }), []);
});

test("the label module does not name a score, a probability, or readiness", () => {
  const source = readFileSync(new URL("./athlete-coach.ts", import.meta.url), "utf8");
  const lines = source.split("\n").filter((line) => !line.includes("BANNED") && !line.includes("readiness_score"));
  const text = lines.join("\n");
  assert.equal(/\b(score|probability|readiness|grade)\b/i.test(text), false);
});
