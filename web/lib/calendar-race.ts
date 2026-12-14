/** Plan-calendar races. The season rules stay in ui/races.py and the race-time route.

A smaller race is under 800 m. The goal date stays the 800. The time form
is that 800, on the race day and every day after it. A Strava row is not a
race time. Nothing here writes a mark.
*/

import { TimeParseError, require800 } from "./time-parse.ts";
import { commitRaceTime, raceTimeError } from "./time-mask.ts";

export const GOAL_RACE = "rr_800_r0_x1";

const SMALLER = /^rr_(\d+)_r0_x1$/;
const NAME = /^[A-Za-z0-9][A-Za-z0-9 '\\-]{0,39}$/;
const ISO = /^\d{4}-\d{2}-\d{2}$/;

export type StoredRace = {
  id: string;
  date: string;
  meters: number;
  name?: string;
};

export type RaceActual = {
  template_id?: string;
  text?: string;
  kind?: string;
  source?: string;
  committed?: boolean;
  unconfirmed?: boolean;
};

export type DayOffer = {
  date: string;
  inMonth: boolean;
  templateId: string;
};

export function readRaces(raw: unknown): StoredRace[] {
  if (!Array.isArray(raw)) return [];
  const found: StoredRace[] = [];
  for (const item of raw) {
    if (!item || typeof item !== "object") continue;
    const row = item as Record<string, unknown>;
    const id = row.id;
    const date = row.date;
    const meters = row.meters;
    if (typeof id !== "string" || !id.trim()) continue;
    if (typeof date !== "string" || !ISO.test(date)) continue;
    if (typeof meters !== "number" || !Number.isInteger(meters) || meters <= 0 || meters >= 800) continue;
    const race: StoredRace = { id, date, meters };
    if (typeof row.name === "string" && row.name.trim()) race.name = row.name;
    found.push(race);
  }
  return found;
}

export function smallerMeters(templateId: string | null | undefined): number | null {
  const match = SMALLER.exec((templateId || "").trim());
  if (!match) return null;
  const meters = Number(match[1]);
  if (!Number.isInteger(meters) || meters <= 0 || meters >= 800) return null;
  return meters;
}

export function goalRaceDate(sessions: { date?: string; template_id?: string }[], goalDate: string): string | null {
  const races = sessions.filter(
    (session) => session.template_id === GOAL_RACE && typeof session.date === "string" && ISO.test(session.date),
  );
  const named = races.find((session) => session.date === goalDate);
  return (named || races[0])?.date || null;
}

export function raceOnDate(races: StoredRace[], date: string): StoredRace | null {
  return races.find((race) => race.date === date) || null;
}

export function canAddRace(day: DayOffer, races: StoredRace[], goalDate: string): boolean {
  if (!day.inMonth || !ISO.test(day.date) || !day.templateId) return false;
  if (day.templateId === GOAL_RACE || day.date === goalDate) return false;
  if (smallerMeters(day.templateId) != null) return false;
  if (raceOnDate(races, day.date)) return false;
  return true;
}

export function canPlaceRace(day: DayOffer, races: StoredRace[], goalDate: string, fromDate: string): boolean {
  if (!fromDate || day.date === fromDate) return false;
  return canAddRace(day, races, goalDate);
}

/** The 800 time form is on the race day and every later day. */
export function raceTimeOpen(today: string, raceDate: string): boolean {
  if (!ISO.test(today) || !ISO.test(raceDate)) return false;
  return today >= raceDate;
}

/** The clock the runner saved on the 800. A Strava row and an unconfirmed fill stay off. */
export function storedRaceTime(actuals: Record<string, RaceActual> | null | undefined, date: string): string | null {
  if (!actuals || !date) return null;
  const row = actuals[date];
  if (!row || row.template_id !== GOAL_RACE) return null;
  if (row.unconfirmed === true) return null;
  if (row.source === "strava" || row.source === "strava_derived") return null;
  if (row.kind !== "race" && row.committed !== true) return null;
  if (typeof row.text !== "string") return null;
  const text = row.text.trim();
  return text || null;
}

export function raceBody(meters: number, name: string): { meters: number; name?: string } | { error: string } {
  if (!Number.isInteger(meters) || meters <= 0 || meters >= 800) {
    return { error: "A smaller race is under 800 m." };
  }
  const named = name.trim();
  if (!named) return { meters };
  if (!NAME.test(named)) return { error: "Enter a name of up to 40 characters." };
  return { meters, name: named };
}

export function raceTimeText(value: string): { text: string } | { error: string } {
  const committed = commitRaceTime(value.trim());
  const format = raceTimeError(committed);
  if (format) return { error: format };
  try {
    return { text: require800(committed, "Enter a time like 2:02.00.").text };
  } catch (caught) {
    if (caught instanceof TimeParseError) return { error: caught.message };
    throw caught;
  }
}
