import assert from "node:assert/strict";
import test from "node:test";
import {
  AREAS,
  BLOCK_OFF_HARD,
  BLOCK_OFF_LONG,
  BLOCK_PLYO_FREE,
  BLOCK_PRE_RACE_CAP,
  BLOCK_RACE_CLEAR,
  BLOCK_SPACING,
  BONE_MESSAGE,
  EXERCISES,
  GENERAL_IDS,
  INJURY_DISCLAIMER,
  PLYO_IDS,
  PRE_RACE_NOTE,
  WEEKLY_STRENGTH_SET,
  blockReasons,
  dayBlocks,
  exercisesFor,
  generalExerciseIds,
  generalOffsets,
  inPreRaceCap,
  areaWaiting,
  isGeneralDay,
  isRebuildingDay,
  levelDue,
  levelOn,
  rebuildingDates,
} from "./injury-content.ts";
import type { StretchSession } from "./stretch-content.ts";

function session(date: string, dow: string, template: string, codes: string[] = []): StretchSession {
  return { date, day_of_week: dow, template_id: template, reason_codes: codes };
}

/** A normal training week. Tuesday and Thursday are hard. Saturday is the long run. */
const WEEK: StretchSession[] = [
  session("2026-11-08", "Sunday", "aer_5000_r0_x1"),
  session("2026-11-09", "Monday", "aer_5000_r0_x1"),
  session("2026-11-10", "Tuesday", "se_400_r90_x6", ["phase_4"]),
  session("2026-11-11", "Wednesday", "aer_5000_r0_x1"),
  session("2026-11-12", "Thursday", "se_300_r180_x4", ["phase_4"]),
  session("2026-11-14", "Saturday", "aer_12000_r0_x1", ["weekly_aerobic_long_run"]),
];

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
  assert.ok(PLYO_IDS.length >= 5);
  for (const id of PLYO_IDS) {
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

test("a level stays at the stored dose until a check-in, including after 14 and 28 days", () => {
  assert.equal(levelOn(0, "2026-11-01", "2026-11-01"), "easy");
  assert.equal(levelOn(0, "2026-11-01", "2026-11-14"), "easy");
  assert.equal(levelOn(0, "2026-11-01", "2026-11-15"), "easy");
  assert.equal(levelOn(0, "2026-11-01", "2026-11-29"), "easy");
  assert.equal(levelOn(1, "2026-11-10", "2026-12-20"), "medium");
  assert.equal(levelOn(2, "2026-11-10", "2026-12-20"), "hard");
  assert.equal(levelOn(0, "2026-12-01", "2026-11-01"), "easy");
  assert.equal(levelDue(0, "2026-11-01", "2026-11-14"), false);
  assert.equal(levelDue(0, "2026-11-01", "2026-11-15"), true);
  assert.equal(levelDue(0, "2026-11-01", "2026-11-29"), true);
  assert.equal(levelDue(2, "2026-11-01", "2026-12-31"), false);
  assert.equal(levelDue(1, "2026-12-01", "2026-11-01"), false);
  assert.equal(areaWaiting({ level: 0, anchor_on: "2026-11-01", reason_codes: [] }, "2026-11-29"), false);
  assert.equal(areaWaiting({ level: 0, anchor_on: "2026-11-01", reason_codes: ["injury_level_waiting"] }, "2026-11-02"), true);
  assert.equal(areaWaiting({ level: 0, anchor_on: "2026-10-04" }, "2026-11-01"), true);
});

test("the weekly strength set is Monday and Thursday, and rebuilding uses three open days", () => {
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
  assert.deepEqual(rebuildingDates("2026-11-10"), ["2026-11-08", "2026-11-11", "2026-11-13"]);
  assert.equal(isRebuildingDay("2026-11-10"), false);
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
  assert.deepEqual(blockReasons("2026-11-09", [race]), [BLOCK_RACE_CLEAR]);
  assert.deepEqual(blockReasons("2026-11-10", [race]), [BLOCK_RACE_CLEAR]);
});

test("a rebuilding area uses that level, bone stress does not load, and general work skips a duplicate", () => {
  const sunday = dayBlocks("2026-11-08", [], [{ areaId: "achilles", level: "easy" }]);
  assert.equal(sunday.some((block) => block.id === "general"), false);
  const achilles = sunday.find((block) => block.id === "achilles");
  assert.ok(achilles);
  assert.deepEqual(
    achilles?.exercises.map((item) => item.exercise.name),
    ["Isometric calf-raise holds"],
  );
  assert.equal(achilles?.exercises[0]?.dose, "3×20 s");
  const hard = exercisesFor("achilles", "hard").map((item) => item.exercise.name);
  assert.deepEqual(hard, ["Weighted bent-knee calf raises", "Pogo hops"]);

  const bone = dayBlocks("2026-11-08", [], [{ areaId: "bone-stress", level: "easy" }]);
  assert.equal(bone[0]?.boneMessage, BONE_MESSAGE);
  assert.equal(bone[0]?.exercises.length, 0);

  const stacked = [
    session("2026-11-08", "Sunday", "se_200_r180_x4", ["phase_2"]),
    session("2026-11-09", "Monday", "se_200_r180_x4", ["phase_2"]),
    session("2026-11-10", "Tuesday", "se_200_r180_x4", ["phase_2"]),
    session("2026-11-11", "Wednesday", "se_200_r180_x4", ["phase_2"]),
    session("2026-11-12", "Thursday", "aer_5000_r0_x1"),
    session("2026-11-13", "Friday", "se_200_r180_x4", ["phase_2"]),
    session("2026-11-14", "Saturday", "aer_12000_r0_x1", ["weekly_aerobic_long_run"]),
  ];
  const thursday = "2026-11-12";
  assert.equal(isGeneralDay(thursday, stacked), true);
  assert.equal(isRebuildingDay(thursday, stacked), true);
  const both = dayBlocks(thursday, stacked, [{ areaId: "glute-med", level: "medium" }]);
  const general = both.find((block) => block.id === "general");
  const names = general?.exercises.map((item) => item.exercise.areaId) ?? [];
  assert.equal(names.includes("glute-med"), false);
  assert.ok(both.some((block) => block.id === "glute-med"));
});

test("rebuild and plyo stay off hard days and the long run", () => {
  const areas = [{ areaId: "achilles", level: "hard" as const }, { areaId: "ankle-sprain", level: "easy" as const }];
  assert.deepEqual(rebuildingDates("2026-11-09", WEEK), ["2026-11-08", "2026-11-11", "2026-11-13"]);

  const tuesday = dayBlocks("2026-11-10", WEEK, areas);
  const saturday = dayBlocks("2026-11-14", WEEK, areas);
  assert.equal(tuesday.some((block) => block.id === "achilles" || block.id === "plyo" || block.id === "ankle-sprain"), false);
  assert.equal(saturday.some((block) => block.id === "achilles" || block.id === "plyo"), false);
  assert.deepEqual(blockReasons("2026-11-10", WEEK), [BLOCK_OFF_HARD]);
  assert.deepEqual(blockReasons("2026-11-14", WEEK), [BLOCK_OFF_LONG]);

  const thursday = dayBlocks("2026-11-12", WEEK, areas);
  assert.ok(thursday.some((block) => block.id === "general"));
  assert.equal(thursday.some((block) => block.id === "achilles" || block.id === "plyo"), false);
  assert.deepEqual(thursday.find((block) => block.id === "general")?.reasonCodes, [WEEKLY_STRENGTH_SET]);

  const sunday = dayBlocks("2026-11-08", WEEK, areas);
  const rebuild = sunday.find((block) => block.id === "achilles");
  const plyo = sunday.find((block) => block.id === "plyo");
  assert.equal(rebuild?.level, "hard");
  assert.deepEqual(
    rebuild?.exercises.map((item) => item.exercise.name),
    ["Weighted bent-knee calf raises"],
  );
  assert.deepEqual(rebuild?.reasonCodes, [BLOCK_SPACING]);
  assert.ok(plyo?.exercises.some((item) => item.exercise.id === "ac-pogo"));
  assert.ok(plyo?.exercises.some((item) => item.exercise.id === "an-hop"));
  assert.equal(rebuild?.exercises.some((item) => item.exercise.id === "ac-pogo"), false);
  assert.deepEqual(plyo?.reasonCodes, [BLOCK_SPACING]);

  const moved = [
    session("2026-11-11", "Wednesday", "aer_14000_r0_x1", ["weekly_aerobic_long_run"]),
    session("2026-11-14", "Saturday", "aer_5000_r0_x1"),
  ];
  assert.equal(isRebuildingDay("2026-11-11", moved), false);
  assert.deepEqual(blockReasons("2026-11-11", moved), [BLOCK_OFF_LONG]);
  assert.equal(dayBlocks("2026-11-11", moved, areas).some((block) => block.id === "plyo"), false);
});

test("hard days come from the plan, not the weekday", () => {
  const flipped = [
    session("2026-11-08", "Sunday", "se_200_r180_x4", ["phase_2"]),
    session("2026-11-09", "Monday", "se_200_r180_x4", ["phase_2"]),
    session("2026-11-10", "Tuesday", "aer_5000_r0_x1", ["extra_easy_day"]),
    session("2026-11-11", "Wednesday", "se_200_r180_x4", ["phase_2"]),
    session("2026-11-12", "Thursday", "se_200_r180_x4", ["phase_2"]),
    session("2026-11-13", "Friday", "aer_5000_r0_x1"),
    session("2026-11-14", "Saturday", "aer_12000_r0_x1", ["weekly_aerobic_long_run"]),
  ];
  assert.deepEqual(rebuildingDates("2026-11-10", flipped), ["2026-11-10", "2026-11-13"]);
  assert.equal(isRebuildingDay("2026-11-08", flipped), false);
  assert.equal(isRebuildingDay("2026-11-11", flipped), false);
  assert.deepEqual(blockReasons("2026-11-08", flipped), [BLOCK_OFF_HARD]);
  assert.deepEqual(blockReasons("2026-11-11", flipped), [BLOCK_OFF_HARD]);
  const tuesday = dayBlocks("2026-11-10", flipped, [{ areaId: "achilles", level: "easy" }]);
  assert.ok(tuesday.some((block) => block.id === "achilles"));
  const qualityTuesday = dayBlocks("2026-11-10", WEEK, [{ areaId: "achilles", level: "easy" }]);
  assert.equal(qualityTuesday.some((block) => block.id === "achilles"), false);
});

test("the 14 days before a race are an easy dose and plyo-free", () => {
  const race = session("2026-11-22", "Sunday", "rr_800_r0_x1");
  const later = session("2026-12-20", "Sunday", "rr_800_r0_x1");
  const early = session("2026-11-01", "Sunday", "aer_5000_r0_x1");
  const edge = session("2026-11-08", "Sunday", "aer_5000_r0_x1");
  const sessions = [early, edge, race, later];
  const areas = [{ areaId: "achilles", level: "hard" as const }, { areaId: "ankle-sprain", level: "medium" as const }];

  assert.equal(inPreRaceCap("2026-11-01", sessions), false);
  assert.equal(inPreRaceCap("2026-11-07", sessions), false);
  assert.equal(inPreRaceCap("2026-11-08", sessions), true);
  assert.equal(inPreRaceCap("2026-11-21", sessions), true);
  assert.equal(inPreRaceCap("2026-11-22", sessions), false);
  assert.equal(inPreRaceCap("2026-11-23", sessions), false);

  const before = dayBlocks("2026-11-01", sessions, areas);
  assert.equal(before.find((block) => block.id === "achilles")?.level, "hard");
  assert.ok(before.some((block) => block.id === "plyo" && block.exercises.some((item) => item.exercise.id === "ac-pogo")));
  assert.deepEqual(before.find((block) => block.id === "achilles")?.reasonCodes, [BLOCK_SPACING]);

  const capped = dayBlocks("2026-11-08", sessions, areas);
  const achilles = capped.find((block) => block.id === "achilles");
  assert.equal(achilles?.level, "easy");
  assert.equal(achilles?.note, PRE_RACE_NOTE);
  assert.deepEqual(
    achilles?.exercises.map((item) => item.exercise.name),
    ["Isometric calf-raise holds"],
  );
  assert.equal(achilles?.exercises[0]?.dose, "3×20 s");
  assert.equal(capped.some((block) => block.id === "plyo"), false);
  const ids = capped.flatMap((block) => block.exercises.map((item) => item.exercise.id));
  assert.equal(ids.includes("ac-pogo"), false);
  assert.equal(ids.includes("an-hop"), false);
  assert.deepEqual(achilles?.reasonCodes, [BLOCK_SPACING, BLOCK_PRE_RACE_CAP, BLOCK_PLYO_FREE]);

  assert.equal(dayBlocks("2026-11-22", sessions, areas).length, 0);
  assert.deepEqual(blockReasons("2026-11-22", sessions), [BLOCK_RACE_CLEAR]);
  assert.equal(dayBlocks("2026-11-21", sessions, areas).length, 0);
  assert.ok(blockReasons("2026-11-21", sessions).includes(BLOCK_RACE_CLEAR));

  const text = JSON.stringify(capped);
  assert.equal(text.includes("probability"), false);
  assert.equal(text.includes("readiness"), false);
  assert.equal(text.includes("\"score\""), false);
});
