/** Display rules for block and season recap lines. The read stays GET /seasons/current/recap. */

import type { RecapPart } from "./types.ts";

const HIDDEN = /\b(?:score|probability|readiness|strava)\b/i;
const WEEK_LINE = /^Week (\d+)\b/;
const EMPTY_VOLUME = /^0 m(?: · 0 m the week before)?\.?$/;

export type RecapWeekRow = {
  week: number;
  completed: string;
  marks: string;
  volume: string;
  next: string;
  unknown: boolean;
  wentWell: string[];
  toWatch: string[];
};

export function publicRecapLine(line: string): boolean {
  return line !== "" && !HIDDEN.test(line) && !/\bUnknown\b/.test(line) && !line.includes("..");
}

export function emptyRecapValue(value: string | undefined): boolean {
  const text = (value || "").trim();
  if (!text || text === "—" || text === "—.") return true;
  return EMPTY_VOLUME.test(text);
}

function clean(value: unknown): string {
  if (typeof value !== "string") return "";
  const text = value.trim();
  if (!publicRecapLine(text)) return "";
  return text;
}

function stripStop(value: string): string {
  return value.endsWith(".") ? value.slice(0, -1) : value;
}

export function recapSummaryLines(part: RecapPart | undefined): string[] {
  const source = part?.lines;
  if (!Array.isArray(source)) return [];
  const kept: string[] = [];
  for (const line of source) {
    if (typeof line !== "string" || !publicRecapLine(line)) continue;
    if (WEEK_LINE.test(line)) continue;
    kept.push(line);
  }
  return kept;
}

function rowFromEntry(entry: NonNullable<RecapPart["entries"]>[number]): RecapWeekRow | null {
  const week = entry.week;
  if (typeof week !== "number" || !Number.isInteger(week) || week < 1) return null;
  const recap = entry.recap || {};
  const review = entry.review || {};
  const unknown = review.unknown === true;
  return {
    week,
    completed: clean(recap.completed),
    marks: clean(recap.marks),
    volume: emptyRecapValue(recap.volume) ? "" : clean(recap.volume),
    next: clean(recap.next),
    unknown,
    wentWell: unknown ? [] : (review.went_well || []).map(clean).filter(Boolean),
    toWatch: unknown ? [] : (review.to_watch || []).map(clean).filter(Boolean),
  };
}

function rowsFromLines(lines: string[]): RecapWeekRow[] {
  const found = new Map<number, RecapWeekRow>();
  const order: number[] = [];
  for (const raw of lines) {
    if (typeof raw !== "string" || !publicRecapLine(raw)) continue;
    const match = WEEK_LINE.exec(raw);
    if (!match) continue;
    const week = Number(match[1]);
    let row = found.get(week);
    if (!row) {
      row = { week, completed: "", marks: "", volume: "", next: "", unknown: false, wentWell: [], toWatch: [] };
      found.set(week, row);
      order.push(week);
    }
    const body = raw.slice(match[0].length).replace(/^[:\s]+/, "");
    if (/no results recorded yet/i.test(raw)) {
      row.unknown = true;
      continue;
    }
    if (/^marks:/i.test(body)) {
      row.marks = stripStop(body.replace(/^marks:\s*/i, ""));
      continue;
    }
    if (/^volume:/i.test(body)) {
      const volume = stripStop(body.replace(/^volume:\s*/i, ""));
      row.volume = emptyRecapValue(volume) ? "" : volume;
      continue;
    }
    if (/went well:/i.test(raw)) {
      row.wentWell.push(stripStop(raw.replace(/^Week \d+ went well:\s*/i, "")));
      continue;
    }
    if (/to watch:/i.test(raw)) {
      row.toWatch.push(stripStop(raw.replace(/^Week \d+ to watch:\s*/i, "")));
      continue;
    }
    if (/^Next week\b|^This is the last week/i.test(body)) {
      row.next = stripStop(body);
      continue;
    }
    if (!row.completed) row.completed = stripStop(body);
  }
  return order.map((week) => found.get(week)!);
}

function emptyWeek(week: number): RecapWeekRow {
  return { week, completed: "", marks: "", volume: "", next: "", unknown: true, wentWell: [], toWatch: [] };
}

function fillSeasonWeeks(rows: RecapWeekRow[]): RecapWeekRow[] {
  if (!rows.length) return rows;
  const byWeek = new Map(rows.map((row) => [row.week, row]));
  const last = Math.max(...rows.map((row) => row.week));
  const filled: RecapWeekRow[] = [];
  for (let week = 1; week <= last; week += 1) {
    filled.push(byWeek.get(week) ?? emptyWeek(week));
  }
  return filled;
}

/** Collapsed Weeks-tab status. Unknown weeks use the recap empty sentence. */
export function recapWeekStatus(row: RecapWeekRow): string {
  if (row.unknown) return "No results recorded yet";
  const completed = (row.completed || "").trim();
  return completed || "No results recorded yet";
}

/** The plan week marked current, or null when the season is finished or not started. */
export function currentPlanWeek(weeks: { week: number; status?: string | null }[] | undefined): number | null {
  if (!weeks) return null;
  const current = weeks.find((row) => row.status === "current");
  return current ? current.week : null;
}

export function recapWeekRows(part: RecapPart | undefined, fillGaps = false): RecapWeekRow[] {
  const lines = Array.isArray(part?.lines) ? part.lines : [];
  const entries = part?.entries;
  if (Array.isArray(entries) && entries.length) {
    const rows: RecapWeekRow[] = [];
    for (const entry of entries) {
      if (!entry || typeof entry !== "object") continue;
      const row = rowFromEntry(entry);
      if (!row) continue;
      rows.push(row);
    }
    if (rows.length) return fillGaps ? fillSeasonWeeks(rows) : rows;
  }
  const fromLines = rowsFromLines(lines);
  return fillGaps ? fillSeasonWeeks(fromLines) : fromLines;
}
