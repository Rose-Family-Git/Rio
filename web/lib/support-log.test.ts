import assert from "node:assert/strict";
import test from "node:test";
import { CORE_EXERCISES, circuitFor, coreSupportExercises } from "./core-content.ts";
import { AREAS, EXERCISES as INJURY, dayBlocks, exercisesFor, injurySupportExercises } from "./injury-content.ts";
import {
  doseDraft,
  draftsFor,
  isSupportId,
  loggedLine,
  supportSessionBody,
  supportSlug,
} from "./support-log.ts";
import { EXERCISES, ROUTINES, exercisesOf, stretchSupportExercises } from "./stretch-content.ts";

const quality = { date: "2026-11-10", day_of_week: "Tuesday", template_id: "se_400_r90_x6", reason_codes: ["phase_4"] };

test("stretch, core, and injury exercises each have one support id", () => {
  const stretch = stretchSupportExercises(EXERCISES);
  assert.equal(stretch.length, EXERCISES.length);
  assert.equal(new Set(stretch.map((row) => row.id)).size, stretch.length);
  for (const row of stretch) {
    assert.equal(isSupportId(row.id), true, row.name);
    assert.equal(row.id, supportSlug(row.name));
  }
  for (const routine of ROUTINES) {
    const lines = stretchSupportExercises(exercisesOf(routine));
    assert.equal(new Set(lines.map((row) => row.id)).size, lines.length, routine.id);
    assert.equal(new Set(lines.map((row) => row.name)).size, lines.length, routine.id);
  }

  for (const row of coreSupportExercises(CORE_EXERCISES)) assert.equal(isSupportId(row.id), true, row.id);
  const circuit = circuitFor("2026-11-10", [quality]);
  assert.ok(circuit);
  const core = coreSupportExercises(circuit.exercises);
  assert.equal(new Set(core.map((row) => row.id)).size, core.length);
  assert.equal(new Set(core.map((row) => row.name)).size, core.length);
  assert.ok(core.length > 1);

  for (const row of injurySupportExercises(INJURY.map((exercise) => ({ exercise, dose: exercise.doses.easy })))) {
    assert.equal(isSupportId(row.id), true, row.id);
  }
  const monday = dayBlocks("2026-11-09", [], []);
  assert.equal(monday[0]?.id, "general");
  const strength = injurySupportExercises(monday[0].exercises);
  assert.equal(strength.length, 4);
  assert.deepEqual(
    strength.map((row) => row.id),
    monday[0].exercises.map((item) => item.exercise.id),
  );
  for (const area of AREAS) {
    for (const level of ["easy", "medium", "hard"] as const) {
      const lines = injurySupportExercises(exercisesFor(area.id, level));
      assert.equal(new Set(lines.map((row) => row.id)).size, lines.length, `${area.id} ${level}`);
    }
  }
});

test("a dose starts the sets and the reps or seconds", () => {
  assert.deepEqual(doseDraft("2×10 per side"), { sets: "2", amount: "10", measure: "reps" });
  assert.deepEqual(doseDraft("3×20 s"), { sets: "3", amount: "20", measure: "seconds" });
  assert.deepEqual(doseDraft("40 s"), { sets: "1", amount: "40", measure: "seconds" });
  assert.deepEqual(doseDraft("30-45 s"), { sets: "1", amount: "30", measure: "seconds" });
  assert.deepEqual(doseDraft("10 each way per foot"), { sets: "1", amount: "10", measure: "reps" });
  assert.deepEqual(doseDraft("2×20 m"), { sets: "2", amount: "", measure: "reps" });
  assert.deepEqual(doseDraft("20 m each"), { sets: "1", amount: "", measure: "reps" });
  const draft = draftsFor([{ id: "plank", name: "Plank", dose: "40 s", measure: "seconds" }]);
  assert.equal(draft.plank?.load, "");
  assert.equal(draft.plank?.amount, "40");
});

test("the log is one line per exercise and leaves the pace fields off", () => {
  const parsed = supportSessionBody({
    part: "general",
    day: "2026-11-09",
    rows: [
      { id: "gm-clamshell", measure: "reps", sets: "3", amount: "12", load: "0" },
      { id: "ac-iso", measure: "seconds", sets: "3", amount: "30", load: "12.5" },
    ],
  });
  assert.equal(parsed.ok, true);
  if (!parsed.ok) return;
  assert.deepEqual(parsed.body, {
    part: "general",
    day: "2026-11-09",
    items: [{ id: "gm-clamshell" }, { id: "ac-iso" }],
    result: [
      { id: "gm-clamshell", sets: 3, reps: 12, load: 0 },
      { id: "ac-iso", sets: 3, seconds: 30, load: 12.5 },
    ],
  });
  const text = JSON.stringify(parsed.body);
  assert.equal(text.includes("score"), false);
  assert.equal(text.includes("probability"), false);
  assert.equal(text.includes("readiness"), false);
  assert.equal(loggedLine("Clamshells", parsed.body.result[0]), "Clamshells: 3 sets, 12 reps, load 0");
  assert.equal(loggedLine("Isometric calf-raise holds", parsed.body.result[1]), "Isometric calf-raise holds: 3 sets, 30 seconds, load 12.5");
});

test("a missing load, a bad id, and a duplicate are refused in the route's words", () => {
  const missing = supportSessionBody({
    part: "core",
    day: "2026-11-10",
    rows: [{ id: "plank", measure: "seconds", sets: "1", amount: "40", load: "" }],
  });
  assert.deepEqual(missing, { ok: false, error: "Enter the load for each exercise." });

  const bothEnds = supportSessionBody({
    part: "core",
    day: "2026-11-10",
    rows: [{ id: "plank", measure: "reps", sets: "1", amount: "", load: "0" }],
  });
  assert.deepEqual(bothEnds, { ok: false, error: "Enter the reps for each exercise." });

  const seconds = supportSessionBody({
    part: "core",
    day: "2026-11-10",
    rows: [{ id: "plank", measure: "seconds", sets: "2", amount: "0", load: "0" }],
  });
  assert.deepEqual(seconds, { ok: false, error: "Enter the seconds for each exercise." });

  const named = supportSessionBody({
    part: "Core",
    day: "2026-11-10",
    rows: [{ id: "plank", measure: "reps", sets: "1", amount: "6", load: "0" }],
  });
  assert.deepEqual(named, { ok: false, error: "Name the part with lowercase letters, digits, and hyphens." });

  const day = supportSessionBody({
    part: "core",
    day: "2026-02-31",
    rows: [{ id: "plank", measure: "reps", sets: "1", amount: "6", load: "0" }],
  });
  assert.deepEqual(day, { ok: false, error: "Enter the day as YYYY-MM-DD." });

  const id = supportSessionBody({
    part: "core",
    day: "2026-11-10",
    rows: [{ id: "Plank", measure: "reps", sets: "1", amount: "6", load: "0" }],
  });
  assert.deepEqual(id, { ok: false, error: "Name each exercise with lowercase letters, digits, and hyphens." });

  const twice = supportSessionBody({
    part: "core",
    day: "2026-11-10",
    rows: [
      { id: "plank", measure: "reps", sets: "1", amount: "6", load: "0" },
      { id: "plank", measure: "reps", sets: "1", amount: "6", load: "0" },
    ],
  });
  assert.deepEqual(twice, { ok: false, error: "Each exercise is logged once." });

  const empty = supportSessionBody({ part: "core", day: "2026-11-10", rows: [] });
  assert.deepEqual(empty, { ok: false, error: "Log every exercise in the list." });

  const heavy = supportSessionBody({
    part: "core",
    day: "2026-11-10",
    rows: [{ id: "plank", measure: "reps", sets: "1", amount: "6", load: "1001" }],
  });
  assert.deepEqual(heavy, { ok: false, error: "Enter the load for each exercise." });
});
