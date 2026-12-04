/**
 * Three Sunday starts for one race date.
 * The week count matches engines/season.py season_length_weeks, and the
 * phase table matches phase_lengths. Keep the two copies together.
 */

const ISO = /^(\d{4})-(\d{2})-(\d{2})$/;
const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"] as const;
const PHASE_8_WEEKS = 2;
const LATE_CAPS = [
  [7, 2],
  [6, 3],
  [5, 3],
] as const;
const EARLY_CAPS = [
  [1, 4],
  [2, 3],
  [3, 3],
  [4, 3],
] as const;

export const SEASON_START_WEEKS = [24, 16, 8] as const;
export const SEASON_START_REASON = "season_start_sunday";

export type SeasonStart = {
  weeks: (typeof SEASON_START_WEEKS)[number];
  startDate: string;
  goalDate: string;
  phaseLengths: number[];
  reasonCode: typeof SEASON_START_REASON;
};

export function calendarDate(iso: string): Date | null {
  const match = ISO.exec(iso.trim());
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (year < 1 || month < 1 || month > 12 || day < 1) return null;
  const date = new Date(Date.UTC(year, month - 1, day));
  // Date.UTC maps years 0–99 onto 1900–1999. Put the real year back.
  if (year < 100) date.setUTCFullYear(year, month - 1, day);
  if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) return null;
  return date;
}

export function isCalendarDate(iso: string): boolean {
  return calendarDate(iso) !== null;
}

function shiftDays(day: Date, days: number): Date {
  const next = new Date(day.getTime());
  next.setUTCDate(next.getUTCDate() + days);
  return next;
}

function isoFrom(day: Date): string | null {
  const year = day.getUTCFullYear();
  if (year < 1 || year > 9999) return null;
  const month = String(day.getUTCMonth() + 1).padStart(2, "0");
  const date = String(day.getUTCDate()).padStart(2, "0");
  return `${String(year).padStart(4, "0")}-${month}-${date}`;
}

function sundayOnOrBefore(day: Date): Date {
  return shiftDays(day, -day.getUTCDay());
}

/** Sunday–Saturday weeks from the start week through the goal week. */
export function seasonLengthWeeks(startIso: string, goalIso: string): number {
  const start = calendarDate(startIso);
  const goal = calendarDate(goalIso);
  if (!start) throw new Error("start_date is not a calendar date");
  if (!goal) throw new Error("goal_date is not a calendar date");
  if (goal.getTime() < start.getTime()) throw new Error("goal_date is before start_date");
  const startWeek = sundayOnOrBefore(start);
  const goalWeek = sundayOnOrBefore(goal);
  if (!isoFrom(startWeek) || !isoFrom(goalWeek)) throw new Error("start_date is not a calendar date");
  const days = Math.round((goalWeek.getTime() - startWeek.getTime()) / 86_400_000);
  return Math.floor(days / 7) + 1;
}

function fillCaps(lengths: number[], rest: number, caps: readonly (readonly [number, number])[]): number {
  for (const [phase, cap] of caps) {
    const take = Math.min(cap - lengths[phase - 1], rest);
    lengths[phase - 1] += take;
    rest -= take;
  }
  return rest;
}

function rotateEarly(lengths: number[], rest: number): void {
  let index = 0;
  while (rest > 0) {
    lengths[index % 4] += 1;
    rest -= 1;
    index += 1;
  }
}

/** Eight week-counts, phase 1 first. Same rule as engines/season.py. */
export function phaseLengths(weeks: number): number[] {
  if (!Number.isInteger(weeks)) throw new Error("weeks is not a whole number");
  if (weeks < 0) throw new Error("weeks is negative");
  if (weeks === 0) return [0, 0, 0, 0, 0, 0, 0, 0];
  const lengths = [0, 0, 0, 0, 0, 0, 0, 0];
  if (weeks >= 8) {
    const taper = weeks === 8 ? 1 : PHASE_8_WEEKS;
    for (let index = 0; index < 7; index += 1) lengths[index] = 1;
    lengths[7] = taper;
    let rest = weeks - 7 - taper;
    rest = fillCaps(lengths, rest, EARLY_CAPS);
    rest = fillCaps(lengths, rest, LATE_CAPS);
    rotateEarly(lengths, rest);
    return lengths;
  }
  lengths[7] = weeks === 1 ? 1 : PHASE_8_WEEKS;
  let rest = weeks - lengths[7];
  rest = fillCaps(lengths, rest, LATE_CAPS);
  rest = fillCaps(lengths, rest, EARLY_CAPS);
  rotateEarly(lengths, rest);
  return lengths;
}

export function weekdayName(iso: string): string {
  const day = calendarDate(iso);
  if (!day) return "";
  return WEEKDAYS[day.getUTCDay()] ?? "";
}

/** Three Sunday starts. 24 weeks, then 16, then 8. */
export function seasonStartSundays(raceIso: string): SeasonStart[] {
  const goal = calendarDate(raceIso);
  if (!goal) throw new Error("goal_date is not a calendar date");
  const goalDate = isoFrom(goal);
  const goalWeek = sundayOnOrBefore(goal);
  if (!goalDate || !isoFrom(goalWeek)) throw new Error("start_date is not a calendar date");
  return SEASON_START_WEEKS.map((weeks) => {
    const start = shiftDays(goalWeek, -(weeks - 1) * 7);
    const startDate = isoFrom(start);
    if (!startDate) throw new Error("start_date is not a calendar date");
    const counted = seasonLengthWeeks(startDate, goalDate);
    const lengths = phaseLengths(counted);
    const expected = phaseLengths(weeks);
    const sum = lengths.reduce((total, count) => total + count, 0);
    if (weekdayName(startDate) !== "Sunday" || counted !== weeks || lengths.join() !== expected.join() || sum !== weeks) {
      throw new Error("start week does not match phase_lengths");
    }
    return {
      weeks,
      startDate,
      goalDate,
      phaseLengths: lengths,
      reasonCode: SEASON_START_REASON,
    };
  });
}

export function phaseLengthsLabel(lengths: readonly number[]): string {
  return `Phase lengths ${lengths.join(", ")}.`;
}
