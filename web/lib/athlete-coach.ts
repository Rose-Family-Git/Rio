/** Athlete-side coach labels. Rules only. A missing coach name draws nothing.

GET /teams/mine does not include exercise rows. `readExercises` keeps a row
only when a response carries one. Ticking a box is a log. It is not a mark.
*/

import { GOAL_RACE, smallerMeters } from "./calendar-race.ts";
import { addDays, weekdayName } from "./plan.ts";
import { workoutLabel } from "./team-home.ts";

const ISO = /^\d{4}-\d{2}-\d{2}$/;
const LOCK = "coach_session_locked";
const GOAL_NAME = "800 m race";
const BANNED = new Set(["score", "probability", "readiness", "readiness_score", "grade"]);
const SHORT = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

export type PlanRace = {
  id: string;
  date: string;
  meters: number;
  name?: string;
  coachEventId?: string;
};

export type CoachExercise = {
  id: string;
  placedOn: string;
  exerciseId: string;
  logged: boolean;
};

export type ShareFlags = {
  results?: boolean;
  health?: boolean;
};

function clean(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function banned(row: object): boolean {
  return Object.keys(row).some((key) => BANNED.has(key));
}

/** Smaller races on the season plan. An 800 stays the goal, not a row here. */
export function readPlanRaces(raw: unknown): PlanRace[] {
  if (!Array.isArray(raw) || banned(raw)) return [];
  const found: PlanRace[] = [];
  for (const item of raw) {
    if (!item || typeof item !== "object" || banned(item)) continue;
    const row = item as Record<string, unknown>;
    const id = clean(row.id);
    const date = clean(row.date);
    const meters = row.meters;
    if (!id || !ISO.test(date)) continue;
    if (typeof meters !== "number" || !Number.isInteger(meters) || meters <= 0 || meters >= 800) continue;
    const race: PlanRace = { id, date, meters };
    const name = clean(row.name);
    if (name) race.name = name;
    const coachEventId = clean(row.coach_event_id);
    if (coachEventId) race.coachEventId = coachEventId;
    found.push(race);
  }
  return found;
}

/** Exercise rows when a payload includes them. The current mine body does not. */
export function readExercises(raw: unknown): CoachExercise[] {
  if (!Array.isArray(raw) || banned(raw)) return [];
  const found: CoachExercise[] = [];
  for (const item of raw) {
    if (!item || typeof item !== "object" || banned(item)) continue;
    const row = item as Record<string, unknown>;
    const id = clean(row.id);
    const placedOn = clean(row.placed_on);
    const exerciseId = clean(row.exercise_id);
    if (!id || !ISO.test(placedOn) || !exerciseId) continue;
    found.push({ id, placedOn, exerciseId, logged: row.logged === true });
  }
  return found;
}

export function exercisesFrom(home: unknown): CoachExercise[] {
  if (!home || typeof home !== "object" || banned(home)) return [];
  return readExercises((home as { exercises?: unknown }).exercises);
}

export function coachName(home: { membership?: { coach_name?: string } | null } | null | undefined): string {
  if (!home?.membership) return "";
  return clean(home.membership.coach_name);
}

export function setByLabel(coach: string, codes: readonly string[] | null | undefined): string | null {
  const name = coach.trim();
  if (!name || !codes?.includes(LOCK)) return null;
  return `Set by ${name}`;
}

export function raceAddedLabel(coach: string, race: PlanRace | null | undefined): string | null {
  const name = coach.trim();
  if (!name || !race?.coachEventId) return null;
  return `Race day · added by ${name}`;
}

export function isGoalSession(templateId: string | null | undefined): boolean {
  return (templateId || "").trim() === GOAL_RACE;
}

export function goalRaceLabel(templateId: string | null | undefined, name?: string | null): string | null {
  if (!isGoalSession(templateId)) return null;
  return `Goal race · ${clean(name) || GOAL_NAME}`;
}

export function raceChipLabel(input: { templateId?: string | null; race?: PlanRace | null }): string | null {
  if (isGoalSession(input.templateId)) return goalRaceLabel(input.templateId, input.race?.name);
  if (input.race) return input.race.name?.trim() || `${input.race.meters} m`;
  const meters = smallerMeters(input.templateId);
  if (meters != null) return `${meters} m`;
  return null;
}

export function stripText(templateId: string | null | undefined, chip: string | null): string {
  if (chip) return chip;
  const id = (templateId || "").trim();
  if (!id) return "Rest";
  return workoutLabel(id);
}

export function weekDates(sunday: string): string[] {
  if (!ISO.test(sunday)) return [];
  return Array.from({ length: 7 }, (_, index) => addDays(sunday, index));
}

export function shortWeekday(iso: string): string {
  const index = WEEKDAYS.indexOf(weekdayName(iso));
  return index >= 0 ? SHORT[index] : "";
}

export function exerciseWords(exerciseId: string): string {
  return workoutLabel(exerciseId);
}

/** A passed day that was not logged stays not done. The box does not write a mark. */
export function exerciseStatus(today: string, placedOn: string, logged: boolean): "logged" | "open" | "not_done" {
  if (logged) return "logged";
  if (ISO.test(today) && ISO.test(placedOn) && today > placedOn) return "not_done";
  return "open";
}

export function shareFooter(coach: string, share: ShareFlags | null | undefined): string | null {
  const name = coach.trim();
  if (!name || !share) return null;
  const parts = ["plan"];
  if (share.results !== false) parts.push("results");
  if (share.health === true) parts.push("heart rate, injuries, and recovery routines");
  return `Shared with ${name}: ${parts.join(", ")}.`;
}

export function fromCoachHeading(coach: string): string | null {
  const name = coach.trim();
  if (!name) return null;
  return `From ${name}`;
}
