/**
 * Signed-out 800 preview. Splits reuse the /tools/800 race model.
 * This module does not fetch, and it does not store a score.
 */

import { parseTool800Clock, splitClock, tool800RowFromTenths } from "./tool-800.ts";

export const PREVIEW_STORAGE_KEY = "rio-preview";
export const PREVIEW_BAD_TIME = "Enter an 800 time from 1:30.0 through 4:10.0, with tenths if you have them.";
export const PREVIEW_BAD_DATE = "Pick a race date after today.";

const ISO = /^(\d{4})-(\d{2})-(\d{2})$/;

export type PreviewPayload = {
  v: 1;
  current: string;
  goal: string;
  raceDate: string;
};

export type LocalDay = { year: number; month: number; day: number };

export type PreviewStorage = {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
};

/** Visitor local calendar day. Uses getFullYear/getMonth/getDate, not UTC ISO. */
export function localToday(now: Date = new Date()): LocalDay {
  return { year: now.getFullYear(), month: now.getMonth() + 1, day: now.getDate() };
}

export function isoFromLocal(day: LocalDay): string {
  const month = String(day.month).padStart(2, "0");
  const date = String(day.day).padStart(2, "0");
  return `${day.year}-${month}-${date}`;
}

export function parseIsoDay(value: string): LocalDay | null {
  const match = ISO.exec(value.trim());
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (month < 1 || month > 12 || day < 1) return null;
  const last = new Date(Date.UTC(year, month, 0)).getUTCDate();
  if (day > last) return null;
  return { year, month, day };
}

/** Whole calendar days from today to the race, using UTC midnights so DST cannot add a day. */
export function calendarDaysUntil(today: LocalDay, race: LocalDay): number {
  const start = Date.UTC(today.year, today.month - 1, today.day);
  const end = Date.UTC(race.year, race.month - 1, race.day);
  return (end - start) / 86400000;
}

export function weeksToRace(today: LocalDay, raceDate: string): number | null {
  const race = parseIsoDay(raceDate);
  if (!race) return null;
  const days = calendarDaysUntil(today, race);
  if (days <= 0) return null;
  return Math.ceil(days / 7);
}

export function weeksLine(weeks: number): string {
  return weeks === 1 ? "1 week to race day" : `${weeks} weeks to race day`;
}

export function gapLine(currentTenths: number, goalTenths: number): string {
  if (goalTenths < currentTenths) {
    const drop = ((currentTenths - goalTenths) / 10).toFixed(1);
    return `You are aiming to drop ${drop} s.`;
  }
  if (goalTenths === currentTenths) return "Your goal matches your current time.";
  return "Your goal is slower than your current time.";
}

export function goalSplitPreview(goalTenths: number): {
  split200: string;
  split400: string;
  split600: string;
  finish: string;
} {
  const row = tool800RowFromTenths(goalTenths);
  return {
    split200: row.splits[0],
    split400: row.splits[1],
    split600: row.splits[2],
    finish: row.splits[3],
  };
}

export function parsePreviewClock(value: string): number | null {
  return parseTool800Clock(value);
}

export function previewPayload(current: string, goal: string, raceDate: string): PreviewPayload | null {
  const currentTenths = parsePreviewClock(current);
  const goalTenths = parsePreviewClock(goal);
  if (currentTenths == null || goalTenths == null) return null;
  if (!parseIsoDay(raceDate)) return null;
  return {
    v: 1,
    current: splitClock(currentTenths),
    goal: splitClock(goalTenths),
    raceDate: raceDate.trim(),
  };
}

export function parsePreviewPayload(raw: string | null): PreviewPayload | null {
  if (!raw) return null;
  try {
    const value = JSON.parse(raw) as Partial<PreviewPayload>;
    if (value?.v !== 1) return null;
    if (typeof value.current !== "string" || typeof value.goal !== "string" || typeof value.raceDate !== "string") {
      return null;
    }
    return previewPayload(value.current, value.goal, value.raceDate);
  } catch {
    return null;
  }
}

export function writePreview(storage: PreviewStorage, payload: PreviewPayload): boolean {
  try {
    storage.setItem(PREVIEW_STORAGE_KEY, JSON.stringify(payload));
    return true;
  } catch {
    return false;
  }
}

export function takePreview(storage: PreviewStorage): PreviewPayload | null {
  let raw: string | null = null;
  try {
    raw = storage.getItem(PREVIEW_STORAGE_KEY);
    storage.removeItem(PREVIEW_STORAGE_KEY);
  } catch {
    return null;
  }
  return parsePreviewPayload(raw);
}

let heldPreview: PreviewPayload | null | undefined;

/** Read and clear rio-preview once per page load, including a Strict Mode remount. */
export function takePreviewCarry(storage: PreviewStorage): PreviewPayload | null {
  if (heldPreview !== undefined) return heldPreview;
  heldPreview = takePreview(storage);
  return heldPreview;
}

export function releasePreviewCarry(): void {
  heldPreview = undefined;
}
