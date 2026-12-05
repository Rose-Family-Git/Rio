/**
 * Injury-prevention library.
 * Names, doses, and how-tos live here. They are not stored in the database.
 * Which days and which level are rules: a date, the plan, and the saved areas decide them.
 * Rebuild and plyo blocks stay off a hard day and the long run. Hard days are the plan's
 * quality sessions. The weekday does not decide them. The 14 days before an 800 use the
 * easy dose and leave the jumps out.
 * Level dates stay in step with engines/injury.py. A date does not raise a level.
 * A check-in does.
 */

import { toSupportExercise, type SupportExercise } from "./support-log.ts";
import { classifyDay, weekStart, type DayKind, type StretchSession } from "./stretch-content.ts";

export type LevelName = "easy" | "medium" | "hard";

export const LEVELS = ["easy", "medium", "hard"] as const;

export const INJURY_DISCLAIMER = "Not medical advice. See a professional if it hurts.";

export const BONE_MESSAGE = "Walk-run return only. See a doctor first.";

/** Reason code when the fixed weekly strength set is on this day (E3). */
export const WEEKLY_STRENGTH_SET = "weekly_strength_set";

/** A rebuild or plyo block landed on a day the plan left open (MB5). */
export const BLOCK_SPACING = "block_spacing";

/** The plan's hard day has no rebuild block and no plyo block. */
export const BLOCK_OFF_HARD = "block_off_hard";

/** The long run has no rebuild block and no plyo block. */
export const BLOCK_OFF_LONG = "block_off_long";

/** The 800, or the day before it, cleared the blocks. */
export const BLOCK_RACE_CLEAR = "block_race_clear";

/** The 14 days before the 800 keep the easy dose. */
export const BLOCK_PRE_RACE_CAP = "block_pre_race_cap";

/** The 14 days before the 800 leave plyometrics out. */
export const BLOCK_PLYO_FREE = "block_plyo_free";

/** Days before the next 800 that use the easy dose and no jumps. The race day itself stays clear. */
export const PRE_RACE_CAP_DAYS = 14;

export const PRE_RACE_NOTE = "Easy dose before the race. Jumps stay off.";

/** A check-in raised the stored level by one step (MB6). */
export const INJURY_LEVEL_CHECK_IN = "injury_level_check_in";

/** 14 days have passed and the stored level is still the old one. */
export const INJURY_LEVEL_WAITING = "injury_level_waiting";

/** A step back stored one level lower and restarted the 14 days. */
export const INJURY_STEP_BACK = "injury_step_back";

/** Days at a stored level before a check-in may raise it. The anchor day is day 0. */
export const LEVEL_PERIOD_DAYS = 14;

export type InjuryExercise = {
  id: string;
  name: string;
  areaId: string;
  /** Empty means every level. Otherwise the exercise is only for these levels. */
  stages: readonly LevelName[];
  doses: Record<LevelName, string>;
  howTo: string;
};

export type InjuryArea = {
  id: string;
  group: string;
  label: string;
  /** One plain line. The exercise text stays in EXERCISES. */
  blurb: string;
  bone?: boolean;
};

export type AreaLevel = {
  areaId: string;
  level: LevelName;
};

export type DosedExercise = {
  exercise: InjuryExercise;
  dose: string;
};

export type DayBlock = {
  id: string;
  title: string;
  level: LevelName | null;
  exercises: DosedExercise[];
  boneMessage?: string;
  reasonCodes?: readonly string[];
  note?: string;
};

const DOSE = (easy: string, medium: string, hard: string): Record<LevelName, string> => ({ easy, medium, hard });

type Row = [string, string, string, readonly LevelName[], string, string, string, string];

const ROWS: readonly Row[] = [
  ["pf-towel", "Towel scrunches", "plantar-fascia", [], "1×10", "2×12", "3×15", "Sit with a towel flat under the foot and scrunch it toward you with the toes, then reset."],
  ["pf-short-foot", "Short-foot holds", "plantar-fascia", [], "3×10 s", "4×15 s", "5×20 s", "Standing, shorten the arch by drawing the ball of the foot toward the heel without curling the toes, and hold."],
  ["pf-towel-raise", "Single-leg calf raise on a towel roll", "plantar-fascia", [], "1×8 each side", "2×10 each side", "3×12 each side", "Stand on one leg with the toes on a rolled towel, rise onto the ball of the foot, and lower slowly."],

  ["an-balance", "Single-leg balance", "ankle-sprain", [], "2×20 s each side", "3×30 s each side", "3×45 s each side", "Stand on one leg with a soft knee and level hips, using a wall for a fingertip if you need it."],
  ["an-eyes", "Eyes-closed balance", "ankle-sprain", [], "2×10 s each side", "3×15 s each side", "3×20 s each side", "From the same single-leg stance, close the eyes, and open them to reset if you tip."],
  ["an-4way", "Banded 4-way ankle", "ankle-sprain", [], "1×8 each way", "2×10 each way", "3×12 each way", "With a band around the forefoot, move the foot up, down, in, and out while the knee stays still."],
  ["an-hop", "Hop-and-stick", "ankle-sprain", [], "1×6 each side", "2×8 each side", "3×8 each side", "Hop a short distance and stick the landing on one leg, quiet and still, with the knee over the foot."],

  ["pe-eversion", "Banded eversion", "peroneal", [], "2×10 each side", "3×12 each side", "3×15 each side", "Sit with a band around the forefoot and turn the sole outward, then return slowly."],
  ["pe-hops", "Lateral line hops", "peroneal", [], "1×8 each side", "2×10 each side", "3×10 each side", "Hop sideways along a line and stick each landing with the knee tracking over the foot."],

  ["ac-iso", "Isometric calf-raise holds", "achilles", ["easy"], "3×20 s", "4×30 s", "5×45 s", "Rise onto the balls of both feet and hold, with a wall for balance. Stop if the tendon pinches."],
  ["ac-double", "Double-leg straight-leg calf raises", "achilles", ["medium"], "2×8", "3×10", "3×15", "With the knees straight, rise onto the balls of both feet and lower with control."],
  ["ac-single", "Single-leg straight-leg calf raises", "achilles", ["medium"], "2×6 each side", "2×8 each side", "3×10 each side", "Rise on one leg with the knee straight, and take a full three seconds to lower."],
  ["ac-eccentric", "Slow eccentric heel drops", "achilles", ["medium"], "2×6 each side", "3×8 each side", "3×12 each side", "Rise on both feet, shift onto one leg, and lower that heel below a step over three seconds."],
  ["ac-bent", "Weighted bent-knee calf raises", "achilles", ["hard"], "2×8", "3×10", "3×12", "Hold a light weight, bend the knees a little, rise onto the toes, and lower slowly."],
  ["ac-pogo", "Pogo hops", "achilles", ["hard"], "2×10", "3×15", "3×20", "Small quick hops on the balls of the feet, quiet and springy, staying tall."],

  ["so-seated", "Seated calf raises", "soleus", [], "2×10", "3×12", "3×15", "Sit with the knees bent and a weight on the thighs, then rise onto the balls of the feet."],
  ["so-wall", "Weighted wall sit on toes", "soleus", [], "2×20 s", "3×30 s", "3×40 s", "Hold a wall sit with the heels lifted and a light weight in the lap, knees over the toes."],

  ["sh-tib-wall", "Tibialis wall raises", "shins", [], "2×8", "3×10", "3×15", "Stand with the back on a wall and the heels a step out, and lift the toes toward the shins."],
  ["sh-heel-walk", "Heel walks", "shins", [], "20 m", "2×20 m", "3×20 m", "Walk on the heels with the toes lifted and the steps short."],
  ["sh-band", "Banded dorsiflexion", "shins", [], "2×10 each side", "3×12 each side", "3×15 each side", "Anchor a band over the foot and draw the toes toward the shin against the band."],
  ["sh-pogo", "Gradual pogos", "shins", [], "2×8", "2×12", "3×12", "Tiny hops on the balls of the feet. Add a few only when the shins stay quiet."],

  ["pa-spanish", "Spanish squat holds", "patellar", ["easy"], "3×20 s", "4×30 s", "5×45 s", "Loop a band behind the knees, sit back until the shins stay upright, and hold."],
  ["pa-decline", "Slow decline squats", "patellar", ["medium"], "2×6", "3×8", "3×10", "With the heels on a slant, sit down over three seconds and stand without bouncing."],
  ["pa-step", "Step-downs", "patellar", ["medium", "hard"], "2×6 each side", "3×8 each side", "3×10 each side", "Stand on a low step, lower the free heel to the floor, and press back up."],
  ["pa-jump", "Step-down jumps", "patellar", ["hard"], "1×4 each side", "2×5 each side", "2×6 each side", "From the same step, hop down and stick the landing with the knee over the foot. Skip these if the tendon is sore."],

  ["pfps-wall-sit", "Wall sits", "pfps", [], "2×20 s", "3×30 s", "3×45 s", "Slide down a wall until the thighs are near parallel and hold, with the knees over the feet."],
  ["pfps-step", "Step-ups", "pfps", [], "2×8 each side", "3×10 each side", "3×12 each side", "Step up onto a low box, stand tall, and lower with control."],
  ["pfps-band", "Lateral band walks", "pfps", [], "2×8 each side", "3×10 each side", "3×12 each side", "With a band above the knees, sit into a small squat and step sideways without letting the knees cave."],
  ["pfps-box", "Single-leg box squats", "pfps", [], "2×6 each side", "3×8 each side", "3×8 each side", "Sit back to a box on one leg, tap it, and stand without dropping the hip."],

  ["it-side-plank", "Side planks", "it-band", [], "2×15 s each side", "3×25 s each side", "3×35 s each side", "Lie on one forearm in a straight line and hold. Bend the knees if the full plank is too much."],
  ["it-clamshell", "Clamshells", "it-band", [], "2×10 each side", "3×12 each side", "3×15 each side", "Lie on your side with the knees bent and the feet together, and lift the top knee without rolling the hips back."],
  ["it-rdl", "Single-leg RDL", "it-band", [], "2×6 each side", "3×8 each side", "3×10 each side", "Hinge on one leg, reach the other leg back, and keep the hips square as you stand."],
  ["it-step", "Lateral step-downs", "it-band", [], "2×6 each side", "3×8 each side", "3×10 each side", "Stand sideways on a step, lower the free foot by bending the standing knee, and press up."],

  ["gm-clamshell", "Clamshells", "glute-med", [], "2×10 each side", "3×12 each side", "3×15 each side", "Lie on your side with the knees bent and the feet together, and lift the top knee without rolling the hips back."],
  ["gm-side-leg", "Side-lying leg raises", "glute-med", [], "2×8 each side", "3×10 each side", "3×12 each side", "Lie on your side with the top leg straight and lift it a short way, keeping the hips stacked."],
  ["gm-monster", "Monster walks", "glute-med", [], "2×8 each side", "3×10 each side", "3×12 each side", "Band above the knees, sit into a quarter squat, and step forward and out without the knees caving."],
  ["gm-bridge", "Single-leg bridges", "glute-med", [], "2×6 each side", "3×8 each side", "3×10 each side", "Lie on your back, lift the hips, and hold one leg out while the other heel drives the floor."],

  ["hf-knee-drive", "Banded knee drives", "hip-flexors", [], "2×8 each side", "3×10 each side", "3×12 each side", "Anchor a band behind you, stand tall, and drive one knee up against the band."],
  ["hf-march", "Standing march", "hip-flexors", [], "2×10 each side", "3×12 each side", "3×15 each side", "March in place, lifting the knee to hip height and staying tall."],
  ["hf-couch", "Couch stretch", "hip-flexors", [], "2×20 s each side", "2×30 s each side", "2×45 s each side", "Kneel with the back shin up a couch or bench and the front foot on the floor, and stay tall."],

  ["ad-copenhagen-short", "Copenhagen plank, short lever", "adductors", ["easy"], "2×10 s each side", "3×15 s each side", "3×20 s each side", "Side plank with the top leg on a bench near the knee, and hold the bottom leg just off the floor."],
  ["ad-copenhagen-long", "Copenhagen plank, long lever", "adductors", ["medium", "hard"], "2×8 s each side", "2×12 s each side", "3×15 s each side", "Same side plank, with the top foot on the bench so the leg is straighter. Come down if the groin grabs."],
  ["ad-squeeze", "Adductor squeeze holds", "adductors", [], "3×15 s", "4×20 s", "4×25 s", "Sit or lie with a ball or pillow between the knees and squeeze, then ease off."],
  ["ad-lunge", "Side lunges", "adductors", [], "2×6 each side", "3×8 each side", "3×8 each side", "Step wide, sit toward that foot, and keep the other leg straight as you push back."],

  ["hh-iso", "Isometric bridge holds", "high-hamstring", ["easy"], "3×20 s", "4×25 s", "4×30 s", "Lie on your back, lift the hips, and hold. Press through the heels and keep the ribs down."],
  ["hh-single", "Single-leg bridges", "high-hamstring", ["medium"], "2×6 each side", "3×8 each side", "3×10 each side", "From the bridge, extend one leg and hold the hips level while the other heel works."],
  ["hh-rdl", "Romanian deadlifts", "high-hamstring", ["medium", "hard"], "2×6", "3×8", "3×8", "Hinge with a soft knee until the hamstrings load, then stand tall without rounding the back."],
  ["hh-slide", "Sliding leg curls", "high-hamstring", ["hard"], "2×6", "3×8", "3×10", "Lie on your back with the heels on sliders, lift the hips, and curl the heels toward you."],

  ["hs-assisted", "Assisted Nordics", "hamstring-strain", ["easy", "medium"], "2×3", "3×4", "3×5", "Kneel with the feet held, lower slowly, and push back up with your hands."],
  ["hs-nordic", "Nordics", "hamstring-strain", ["hard"], "2×3", "3×4", "3×5", "Same kneeling lower, with less help from the hands. Stop the set if the hamstring grabs."],
  ["hs-askip", "A-skips", "hamstring-strain", [], "2×15 m", "3×20 m", "3×20 m", "Skip forward, lifting the knee and snapping the foot down under the hip."],
  ["hs-bound", "Straight-leg bounds", "hamstring-strain", ["medium", "hard"], "2×15 m", "3×20 m", "3×20 m", "Bound forward with a straighter knee, reaching from the hip, and stay tall."],

  ["lb-bird-dog", "Bird dogs", "low-back", [], "2×6 each side", "3×8 each side", "3×8 each side", "On hands and knees, reach the opposite arm and leg long, and keep the hips still."],
  ["lb-dead-bug", "Dead bugs", "low-back", [], "2×6 each side", "3×8 each side", "3×8 each side", "Lie on your back with the arms and knees up, reach the opposite arm and leg away, and keep the low back gently down."],
  ["lb-curl", "McGill curl-ups", "low-back", [], "2×6", "3×6", "3×8", "One knee bent, hands under the low back, and curl the head and shoulders a short way off the floor."],
  ["lb-side-plank", "Side planks", "low-back", [], "2×15 s each side", "3×20 s each side", "3×30 s each side", "Lie on one forearm with the body straight and hold. Bend the knees if you need to."],
];

export const EXERCISES: readonly InjuryExercise[] = ROWS.map(([id, name, areaId, stages, easy, medium, hard, howTo]) => ({
  id,
  name,
  areaId,
  stages,
  doses: DOSE(easy, medium, hard),
  howTo,
}));

const byId = new Map(EXERCISES.map((exercise) => [exercise.id, exercise]));

export function exerciseById(id: string): InjuryExercise | undefined {
  return byId.get(id);
}

export const AREAS: readonly InjuryArea[] = [
  { id: "plantar-fascia", group: "Feet & ankles", label: "Plantar fascia", blurb: "The band under the arch, often sore with the first steps." },
  { id: "ankle-sprain", group: "Feet & ankles", label: "Ankle sprain", blurb: "A rolled ankle that still feels loose or unsure." },
  { id: "peroneal", group: "Feet & ankles", label: "Peroneal tendons", blurb: "The tendons on the outer ankle, sore when you push off." },
  { id: "achilles", group: "Achilles & soleus", label: "Achilles tendon", blurb: "The tendon at the back of the heel, stiff when you rise onto your toes." },
  { id: "soleus", group: "Achilles & soleus", label: "Soleus", blurb: "The deeper calf, a dull ache lower in the leg on easy runs." },
  { id: "shins", group: "Shins", label: "Shins / tibial stress", blurb: "A tender line along the shin that shows up as the run goes on." },
  { id: "bone-stress", group: "Shins", label: "Bone stress", blurb: "A pinpoint sore spot on the bone. This is not a strength set.", bone: true },
  { id: "patellar", group: "Knees", label: "Patellar tendon", blurb: "The tendon under the kneecap, sore on stairs or when you slow down." },
  { id: "pfps", group: "Knees", label: "Patellofemoral pain", blurb: "Ache around the kneecap, often after sitting or on downhills." },
  { id: "it-band", group: "Knees", label: "IT band", blurb: "A sharp spot on the outer knee that builds as the run gets longer." },
  { id: "glute-med", group: "Hips & glutes", label: "Glute med", blurb: "The side of the hip, tired when you stand on one leg." },
  { id: "hip-flexors", group: "Hips & glutes", label: "Hip flexors", blurb: "The front of the hip, tight when you lift the knee." },
  { id: "adductors", group: "Hips & glutes", label: "Adductors / groin", blurb: "The inner thigh, a grab when you stride out or change direction." },
  { id: "high-hamstring", group: "Hamstrings", label: "High hamstring tendon", blurb: "Where the hamstring meets the sit bone, sore when you hinge." },
  { id: "hamstring-strain", group: "Hamstrings", label: "Hamstring strain", blurb: "A pull in the belly of the hamstring, tight when the leg reaches." },
  { id: "low-back", group: "Low back", label: "Low back", blurb: "Stiffness across the low back after running or sitting." },
];

const areaMap = new Map(AREAS.map((area) => [area.id, area]));

export function areaById(id: string): InjuryArea | undefined {
  return areaMap.get(id);
}

export const GROUPS: readonly string[] = [...new Set(AREAS.map((area) => area.group))];

/**
 * Fixed weekly strength set (E3). Whole-body four, easy dose only.
 * Same ids every Monday and Thursday. The dose never progresses.
 */
export const GENERAL_IDS: readonly string[] = [
  "an-balance",
  "ac-iso",
  "gm-clamshell",
  "lb-dead-bug",
];

/** Monday and Thursday. */
export const STRENGTH_SET_OFFSETS: readonly number[] = [1, 4];

/**
 * Jumps, hops, bounds, skips, and pogos. These are the plyo block.
 * The 14 days before a race leave them out.
 */
export const PLYO_IDS: readonly string[] = [
  "an-hop",
  "pe-hops",
  "ac-pogo",
  "sh-pogo",
  "pa-jump",
  "hs-askip",
  "hs-bound",
];

const PLYO = new Set(PLYO_IDS);

const ISO = /^(\d{4})-(\d{2})-(\d{2})$/;

function daysSinceEpoch(iso: string): number {
  const match = ISO.exec(iso);
  if (!match) return 0;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const date = new Date(Date.UTC(year, month - 1, day));
  if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) return 0;
  return Math.floor(date.getTime() / 86400000);
}

function shiftDays(iso: string, days: number): string {
  const match = ISO.exec(iso);
  if (!match) return iso;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const date = new Date(Date.UTC(year, month - 1, day));
  if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) return iso;
  date.setUTCDate(date.getUTCDate() + days);
  const nextMonth = String(date.getUTCMonth() + 1).padStart(2, "0");
  const nextDay = String(date.getUTCDate()).padStart(2, "0");
  return `${date.getUTCFullYear()}-${nextMonth}-${nextDay}`;
}

export function daysBetween(start: string, end: string): number {
  if (!ISO.test(start) || !ISO.test(end)) return 0;
  return daysSinceEpoch(end) - daysSinceEpoch(start);
}

/** The stored level. A date does not raise it. Same rule as engines/injury.py level_index. */
export function levelOn(stored: number, anchorOn: string, on: string): LevelName {
  if (stored !== 0 && stored !== 1 && stored !== 2) return "easy";
  void anchorOn;
  void on;
  return LEVELS[stored];
}

/** True when a check-in may raise the level. Same cut as engines/injury.py level_due. */
export function levelDue(stored: number, anchorOn: string, on: string): boolean {
  if (stored !== 0 && stored !== 1) return false;
  if (!ISO.test(anchorOn) || !ISO.test(on)) return false;
  return daysBetween(anchorOn, on) >= LEVEL_PERIOD_DAYS;
}

/** Waiting when the read includes that code. With no reason codes, the 14-day cut decides. */
export function areaWaiting(
  area: { level: number; anchor_on: string; reason_codes?: readonly string[] },
  today: string,
): boolean {
  if (Array.isArray(area.reason_codes)) return area.reason_codes.includes(INJURY_LEVEL_WAITING);
  return levelDue(area.level, area.anchor_on, today);
}

function weekdayOffset(date: string): number {
  const start = weekStart(date);
  const delta = daysSinceEpoch(date) - daysSinceEpoch(start);
  if (delta < 0 || delta > 6) return -1;
  return delta;
}

/** Monday and Thursday every week (E3). */
export function generalOffsets(date?: string): readonly number[] {
  void date;
  return STRENGTH_SET_OFFSETS;
}

/** Spacing only. A preferred day is skipped when the plan marks it hard, long, or a race. */
const REBUILD_PREFERENCE = [0, 3, 5] as const;

const REBUILD_DAYS = 3;

const LONG_RUN = "weekly_aerobic_long_run";

function sessionOn(date: string, sessions: readonly StretchSession[]): StretchSession | null {
  for (const session of sessions) {
    if (session.date === date) return session;
  }
  return null;
}

export function isRaceOrEve(date: string, sessions: readonly StretchSession[]): boolean {
  const today = sessionOn(date, sessions);
  if (today && classifyDay(date, today) === "race") return true;
  const nextDate = shiftDays(date, 1);
  const next = sessionOn(nextDate, sessions);
  return Boolean(next && classifyDay(nextDate, next) === "race");
}

/**
 * easy, long, race, quality, or rest.
 * A long run is the plan's long-run code on any weekday, or the Saturday long ladder.
 * A hard day is a quality session. Tuesday and Thursday are not hard by themselves.
 */
function planKind(date: string, sessions: readonly StretchSession[]): DayKind {
  const session = sessionOn(date, sessions);
  if (!session) return "rest";
  const kind = classifyDay(date, session);
  if (kind === "race") return "race";
  if ((session.reason_codes || []).includes(LONG_RUN)) return "long";
  return kind;
}

function openForBlock(date: string, sessions: readonly StretchSession[]): boolean {
  if (isRaceOrEve(date, sessions)) return false;
  const kind = planKind(date, sessions);
  return kind !== "quality" && kind !== "long" && kind !== "race";
}

function weekDates(start: string): string[] {
  return [0, 1, 2, 3, 4, 5, 6].map((offset) => shiftDays(start, offset));
}

/** Up to three open days. Sunday, Wednesday, and Friday first, then the other open days. */
export function rebuildingDates(date: string, sessions: readonly StretchSession[] = []): string[] {
  const dates = weekDates(weekStart(date));
  const chosen: string[] = [];
  for (const offset of REBUILD_PREFERENCE) {
    const day = dates[offset];
    if (day && openForBlock(day, sessions)) chosen.push(day);
  }
  for (const day of dates) {
    if (chosen.length >= REBUILD_DAYS) break;
    if (chosen.includes(day)) continue;
    if (openForBlock(day, sessions)) chosen.push(day);
  }
  chosen.sort();
  return chosen;
}

export function isGeneralDay(date: string, sessions: readonly StretchSession[] = []): boolean {
  if (isRaceOrEve(date, sessions)) return false;
  return generalOffsets(date).includes(weekdayOffset(date));
}

export function isRebuildingDay(date: string, sessions: readonly StretchSession[] = []): boolean {
  return rebuildingDates(date, sessions).includes(date);
}

function nextRace(date: string, sessions: readonly StretchSession[]): string | null {
  let found: string | null = null;
  for (const session of sessions) {
    const day = session.date;
    if (!day || day < date) continue;
    if (classifyDay(day, session) !== "race") continue;
    if (!found || day < found) found = day;
  }
  return found;
}

/** True on the 14 days before the next 800. The race day itself is not in this window. */
export function inPreRaceCap(date: string, sessions: readonly StretchSession[] = []): boolean {
  const race = nextRace(date, sessions);
  if (!race) return false;
  const delta = daysBetween(date, race);
  return delta >= 1 && delta <= PRE_RACE_CAP_DAYS;
}

/** Reason codes for this day's rebuild and plyo decision, including a day that shows neither. */
export function blockReasons(date: string, sessions: readonly StretchSession[] = []): string[] {
  const codes: string[] = [];
  if (isRaceOrEve(date, sessions)) codes.push(BLOCK_RACE_CLEAR);
  const kind = planKind(date, sessions);
  if (kind === "quality") codes.push(BLOCK_OFF_HARD);
  if (kind === "long") codes.push(BLOCK_OFF_LONG);
  if (codes.length) return codes;
  if (!isRebuildingDay(date, sessions)) return codes;
  codes.push(BLOCK_SPACING);
  if (inPreRaceCap(date, sessions)) codes.push(BLOCK_PRE_RACE_CAP, BLOCK_PLYO_FREE);
  return codes;
}

/** Same four ids on every strength day. Dose is always the easy string. */
export function generalExerciseIds(date: string): string[] {
  if (!generalOffsets(date).includes(weekdayOffset(date))) return [];
  return [...GENERAL_IDS];
}

/** One log line per dosed exercise. The id is the library id. */
export function injurySupportExercises(items: readonly DosedExercise[]): SupportExercise[] {
  return items.map((item) => toSupportExercise({ id: item.exercise.id, name: item.exercise.name, dose: item.dose }));
}

export function exercisesFor(areaId: string, level: LevelName): DosedExercise[] {
  return EXERCISES.filter((exercise) => exercise.areaId === areaId && (exercise.stages.length === 0 || exercise.stages.includes(level))).map(
    (exercise) => ({ exercise, dose: exercise.doses[level] }),
  );
}

export function dayBlocks(date: string, sessions: readonly StretchSession[], areas: readonly AreaLevel[]): DayBlock[] {
  if (isRaceOrEve(date, sessions)) return [];
  const blocks: DayBlock[] = [];
  const rebuilding = isRebuildingDay(date, sessions);
  const rebuildingIds = new Set(rebuilding ? areas.map((area) => area.areaId) : []);
  if (isGeneralDay(date, sessions)) {
    const exercises = generalExerciseIds(date)
      .map((id) => exerciseById(id))
      .filter((exercise): exercise is InjuryExercise => Boolean(exercise))
      .filter((exercise) => !rebuildingIds.has(exercise.areaId))
      .map((exercise) => ({ exercise, dose: exercise.doses.easy }));
    if (exercises.length) {
      blocks.push({
        id: "general",
        title: "General prevention",
        level: "easy",
        exercises,
        reasonCodes: [WEEKLY_STRENGTH_SET],
      });
    }
  }
  if (!rebuilding) return blocks;
  const capped = inPreRaceCap(date, sessions);
  const reasons = blockReasons(date, sessions);
  const jumps: DosedExercise[] = [];
  for (const area of AREAS) {
    const selected = areas.find((item) => item.areaId === area.id);
    if (!selected) continue;
    if (area.bone) {
      blocks.push({
        id: area.id,
        title: area.label,
        level: null,
        exercises: [],
        boneMessage: BONE_MESSAGE,
        reasonCodes: reasons,
      });
      continue;
    }
    const level = capped ? "easy" : selected.level;
    const strength: DosedExercise[] = [];
    for (const item of exercisesFor(area.id, level)) {
      if (PLYO.has(item.exercise.id)) jumps.push(item);
      else strength.push(item);
    }
    if (!strength.length) continue;
    blocks.push({
      id: area.id,
      title: area.label,
      level,
      exercises: strength,
      reasonCodes: reasons,
      note: capped ? PRE_RACE_NOTE : undefined,
    });
  }
  if (!capped && jumps.length) {
    blocks.push({
      id: "plyo",
      title: "Plyometrics",
      level: null,
      exercises: jumps,
      reasonCodes: [BLOCK_SPACING],
    });
  }
  return blocks;
}
