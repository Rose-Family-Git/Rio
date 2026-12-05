/** Manual-run form. The sentences match api/manual_store.py. Heart rate is optional. */

import { postelWholeSeconds } from "./postel-time.ts";

export const LOG_RUN_TITLE = "Log a run";
export const DATE_LABEL = "Date";
export const DISTANCE_LABEL = "Distance in meters";
export const ELAPSED_LABEL = "Elapsed time in seconds";
export const REPS_LABEL = "Rep times";
export const HR_LABEL = "Avg HR";
export const LOGGED_LABEL = "Logged run";
export const DELETE_LABEL = "Delete";

export const DATE_ERROR = "Enter the run date as YYYY-MM-DD.";
export const DISTANCE_ERROR = "Enter the distance in meters.";
export const ELAPSED_ERROR = "Enter the elapsed time in seconds.";
export const HR_ERROR = "Enter an average heart rate between 30 and 230.";
export const REP_ERROR = "Enter each rep time in seconds.";
export const REPS_LIST_ERROR = "Enter rep times as a list of at most 32 seconds.";

export const HR_HINT = "Optional.";
export const REPS_HINT = "Optional. Enter each rep time in seconds.";

const MAX_DISTANCE_M = 200_000;
const MAX_ELAPSED_S = 24 * 60 * 60;
const MAX_REPS = 32;

export type LogRunBody = {
  date: string;
  distance_m: number;
  elapsed_seconds: number;
  average_hr?: number;
  rep_times?: number[];
};

export type LogRunFields = {
  date: string;
  distance: string;
  elapsed: string;
  heart: string;
  reps: string;
};

export type ManualRun = {
  id: string;
  date: string;
  distance_m: number;
  elapsed_seconds: number;
  average_hr: number | null;
  laps?: { elapsed_seconds: number }[];
};

export type ManualList = {
  activities: ManualRun[];
  source?: string;
  reason_code?: string;
};

function realDay(value: string): boolean {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value.trim());
  if (!match) return false;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const date = new Date(Date.UTC(year, month - 1, day));
  return date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
}

function whole(text: string): number | null {
  if (!/^\d+$/.test(text.trim())) return null;
  const value = Number(text.trim());
  return Number.isSafeInteger(value) ? value : null;
}

/** Elapsed time and rep times. A clock is whole seconds. A fraction is refused. */
function elapsedWhole(text: string): number | null {
  return postelWholeSeconds(text);
}

/** A body the manual-run route accepts, or the same sentence the route returns. */
export function logRunBody(fields: LogRunFields): { ok: true; body: LogRunBody } | { ok: false; error: string } {
  if (!realDay(fields.date)) return { ok: false, error: DATE_ERROR };
  const distanceText = fields.distance.trim();
  const distance = Number(distanceText);
  if (!distanceText || !Number.isFinite(distance) || distance <= 0 || distance > MAX_DISTANCE_M) {
    return { ok: false, error: DISTANCE_ERROR };
  }
  const elapsed = elapsedWhole(fields.elapsed);
  if (elapsed == null || elapsed <= 0 || elapsed > MAX_ELAPSED_S) {
    return { ok: false, error: ELAPSED_ERROR };
  }
  const body: LogRunBody = {
    date: fields.date.trim(),
    distance_m: distance,
    elapsed_seconds: elapsed,
  };
  if (fields.heart.trim()) {
    const heart = whole(fields.heart);
    if (heart == null || heart < 30 || heart > 230) return { ok: false, error: HR_ERROR };
    body.average_hr = heart;
  }
  if (fields.reps.trim()) {
    const parts = fields.reps.trim().split(/[\s,]+/).filter(Boolean);
    if (parts.length > MAX_REPS) return { ok: false, error: REPS_LIST_ERROR };
    const times: number[] = [];
    for (const part of parts) {
      const seconds = elapsedWhole(part);
      if (seconds == null || seconds <= 0 || seconds > MAX_ELAPSED_S) return { ok: false, error: REP_ERROR };
      times.push(seconds);
    }
    if (times.length) body.rep_times = times;
  }
  return { ok: true, body };
}
