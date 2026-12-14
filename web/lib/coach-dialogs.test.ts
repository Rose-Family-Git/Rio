import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  COPY,
  calendarDay,
  eventBody,
  exerciseBody,
  lockBody,
  sessionLocked,
  workoutChoiceLabels,
  writeProblem,
} from "./coach-dialogs.ts";

const MENU = ["se_400_r90_x2", "se_400_r90_x6"];

test("a workout off the allowed list is not a save", () => {
  assert.equal(lockBody("se_400_r90_x6", ["se_400_r90_x2"]), null);
  assert.equal(lockBody("  ", MENU), null);
  assert.equal(lockBody("se_400_r90_x2", []), null);
  assert.deepEqual(lockBody(" se_400_r90_x2 ", ["se_400_r90_x2"]), { template_id: "se_400_r90_x2" });
  const saved = lockBody("se_400_r90_x2", MENU);
  assert.deepEqual(Object.keys(saved || {}), ["template_id"]);
});

test("an exercise off the menu is not posted, and team-wide omits the athlete", () => {
  assert.equal(exerciseBody("2026-12-06", "not_on_menu", MENU, "ada-1"), null);
  assert.equal(exerciseBody("2026-02-31", "se_400_r90_x2", MENU, "ada-1"), null);
  assert.equal(exerciseBody("2026-12-06", "se_400_r90_x2", MENU, null)?.athlete_id, undefined);
  assert.deepEqual(exerciseBody("2026-12-06", "se_400_r90_x2", MENU, null), {
    placed_on: "2026-12-06",
    exercise_id: "se_400_r90_x2",
  });
  assert.equal(exerciseBody("2026-12-06", "se_400_r90_x2", MENU, "ada-1")?.athlete_id, "ada-1");
});

test("a main flag on an event is refused, and a race can be a proposal", () => {
  assert.equal(calendarDay("2026-02-31"), false);
  assert.equal(
    eventBody({ athleteId: "ada-1", day: "2026-12-06", kind: "event", name: "Meet", main: true }),
    null,
  );
  assert.equal(
    eventBody({ athleteId: "ada-1", day: "2026-12-06", kind: "race", name: "  ", main: false }),
    null,
  );
  assert.equal(
    eventBody({ athleteId: "", day: "2026-12-06", kind: "event", name: "Meet", main: false }),
    null,
  );
  assert.deepEqual(
    eventBody({ athleteId: "ada-1", day: "2026-12-06", kind: "race", name: " Club 800 ", main: true }),
    {
      athlete_id: "ada-1",
      event_on: "2026-12-06",
      kind: "race",
      name: "Club 800",
      main: true,
    },
  );
});

test("choice labels stay on the allowed ids", () => {
  assert.deepEqual(workoutChoiceLabels(["se_400_r90_x2", "se_400_r90_x6"]), [
    { id: "se_400_r90_x2", label: "2 × 400 m" },
    { id: "se_400_r90_x6", label: "6 × 400 m" },
  ]);
  assert.equal(workoutChoiceLabels(["an_dn_800to400_r180_x3"])[0]?.label, "an_dn_800to400_r180_x3");
  assert.equal(sessionLocked(["phase_4", "coach_session_locked"]), true);
  assert.equal(sessionLocked(["phase_4"]), false);
});

test("a refused workout uses the allowed-list sentence", () => {
  assert.equal(
    writeProblem({ status: 422, reason: "workout_not_allowed", message: "other" }, COPY.tryAgain),
    COPY.notAllowed,
  );
  assert.equal(writeProblem({ status: 409, reason: "day_done", message: "other" }, COPY.tryAgain), COPY.dayDone);
  assert.equal(writeProblem({ status: 403, reason: "coach_role", message: COPY.coachOnly }, COPY.tryAgain), COPY.coachOnly);
  assert.equal(COPY.notAllowed, "That workout is not on the list for that day.");
  assert.equal(COPY.rioSetsPace, "Rio sets the pace.");
  assert.equal(COPY.athleteLogs, "The athlete logs that exercise.");
});

test("coach dialog sources do not name a score, a probability, or readiness", () => {
  const files = [
    "../components/AssignExercises.tsx",
    "../components/AddEvent.tsx",
    "../components/PickWorkout.tsx",
    "../components/TeamSettings.tsx",
    "../components/CoachDialog.tsx",
    "./coach-dialogs.ts",
  ];
  for (const file of files) {
    const source = readFileSync(new URL(file, import.meta.url), "utf8");
    assert.doesNotMatch(source, /\bscore\b|\bprobability\b|\breadiness\b/, file);
  }
});
