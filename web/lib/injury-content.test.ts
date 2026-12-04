import assert from "node:assert/strict";
import test from "node:test";
import {
  AREAS,
  BONE_MESSAGE,
  EXERCISES,
  GENERAL_IDS,
  INJURY_DISCLAIMER,
  WEEKLY_STRENGTH_SET,
  dayBlocks,
  exercisesFor,
  generalExerciseIds,
  generalOffsets,
  isGeneralDay,
  isRebuildingDay,
  levelOn,
} from "./injury-content.ts";

test("every exercise has three doses and a one-line how-to, and every area is real", () => {
  const areaIds = new Set(AREAS.map((area) => area.id));
  assert.equal(INJURY_DISCLAIMER.includes("Not medical advice"), true);
  assert.equal(BONE_MESSAGE.includes("See a doctor first"), true);
  for (const exercise of EXERCISES) {
    assert.ok(areaIds.has(exercise.areaId), exercise.id);
    assert.ok(exercise.howTo.length > 20, exercise.id);
    assert.equal(exercise.howTo.includes("\n"), false, exercise.id);
    for (const level of ["easy", "medium", "hard"] as const) {
      assert.ok(exercise.doses[level], `${exercise.id} ${level}`);
    }
  }
  assert.equal(GENERAL_IDS.length, 4);
  for (const id of GENERAL_IDS) {
    assert.ok(EXERCISES.some((exercise) => exercise.id === id), id);
  }
  for (const area of AREAS) {
    const count = EXERCISES.filter((exercise) => exercise.areaId === area.id).length;
    if (area.bone) assert.equal(count, 0, area.id);
    else assert.ok(count >= 2, area.id);
    assert.ok(area.blurb.length > 12, area.id);
    assert.equal(area.blurb.includes("\n"), false, area.id);
  }
});

test("a level stays easy for 13 days, then steps up every 14 days", () => {
  assert.equal(levelOn(0, "2026-11-01", "2026-11-01"), "easy");
  assert.equal(levelOn(0, "2026-11-01", "2026-11-14"), "easy");
  assert.equal(levelOn(0, "2026-11-01", "2026-11-15"), "medium");
  assert.equal(levelOn(0, "2026-11-01", "2026-11-29"), "hard");
  assert.equal(levelOn(1, "2026-11-10", "2026-11-10"), "medium");
  assert.equal(levelOn(2, "2026-11-10", "2026-12-20"), "hard");
  assert.equal(levelOn(0, "2026-12-01", "2026-11-01"), "easy");
});

test("the weekly strength set is Monday and Thursday, and rebuilding stays three other days", () => {
  const offsets = generalOffsets("2026-11-09");
  assert.deepEqual(offsets, [1, 4]);
  assert.deepEqual(generalOffsets("2026-11-16"), [1, 4]);
  let general = 0;
  let rebuilding = 0;
  for (let day = 8; day <= 14; day += 1) {
    const date = `2026-11-${String(day).padStart(2, "0")}`;
    if (isGeneralDay(date)) general += 1;
    if (isRebuildingDay(date)) rebuilding += 1;
  }
  assert.equal(general, 2);
  assert.equal(rebuilding, 3);
  assert.equal(isGeneralDay("2026-11-08"), false);
  assert.equal(isGeneralDay("2026-11-09"), true);
  assert.equal(isGeneralDay("2026-11-11"), false);
  assert.equal(isGeneralDay("2026-11-12"), true);
  assert.equal(isGeneralDay("2026-11-13"), false);
  assert.equal(isRebuildingDay("2026-11-10"), true);
});

test("the same four and easy doses every week, and race day and the day before stay clear", () => {
  const monday = generalExerciseIds("2026-11-09");
  const thursday = generalExerciseIds("2026-11-12");
  const nextMonday = generalExerciseIds("2026-11-16");
  assert.deepEqual(monday, [...GENERAL_IDS]);
  assert.deepEqual(thursday, [...GENERAL_IDS]);
  assert.deepEqual(nextMonday, [...GENERAL_IDS]);
  assert.deepEqual(generalExerciseIds("2026-11-11"), []);

  const mondayBlocks = dayBlocks("2026-11-09", [], []);
  const nextBlocks = dayBlocks("2026-11-16", [], []);
  const general = mondayBlocks.find((block) => block.id === "general");
  assert.ok(general);
  assert.deepEqual(general?.reasonCodes, [WEEKLY_STRENGTH_SET]);
  assert.equal(general?.level, "easy");
  assert.deepEqual(
    general?.exercises.map((item) => item.dose),
    GENERAL_IDS.map((id) => EXERCISES.find((exercise) => exercise.id === id)?.doses.easy),
  );
  assert.deepEqual(
    nextBlocks.find((block) => block.id === "general")?.exercises.map((item) => item.exercise.id),
    GENERAL_IDS,
  );

  const race = { date: "2026-11-10", day_of_week: "Tuesday", template_id: "rr_800_r0_x1", reason_codes: [] };
  assert.equal(isGeneralDay("2026-11-09"), true);
  assert.equal(dayBlocks("2026-11-09", [race], []).length, 0);
  assert.equal(dayBlocks("2026-11-10", [race], [{ areaId: "achilles", level: "easy" }]).length, 0);
});

test("a rebuilding area uses that level, bone stress does not load, and general work skips a duplicate", () => {
  const tuesday = dayBlocks("2026-11-10", [], [{ areaId: "achilles", level: "easy" }]);
  assert.equal(tuesday.some((block) => block.id === "general"), false);
  const achilles = tuesday.find((block) => block.id === "achilles");
  assert.ok(achilles);
  assert.deepEqual(
    achilles?.exercises.map((item) => item.exercise.name),
    ["Isometric calf-raise holds"],
  );
  assert.equal(achilles?.exercises[0]?.dose, "3×20 s");
  const hard = exercisesFor("achilles", "hard").map((item) => item.exercise.name);
  assert.deepEqual(hard, ["Weighted bent-knee calf raises", "Pogo hops"]);

  const bone = dayBlocks("2026-11-10", [], [{ areaId: "bone-stress", level: "easy" }]);
  assert.equal(bone[0]?.boneMessage, BONE_MESSAGE);
  assert.equal(bone[0]?.exercises.length, 0);

  const thursday = "2026-11-12";
  assert.equal(isGeneralDay(thursday), true);
  assert.equal(isRebuildingDay(thursday), true);
  const both = dayBlocks(thursday, [], [{ areaId: "glute-med", level: "medium" }]);
  const general = both.find((block) => block.id === "general");
  const names = general?.exercises.map((item) => item.exercise.areaId) ?? [];
  assert.equal(names.includes("glute-med"), false);
  assert.ok(both.some((block) => block.id === "glute-med"));
});
