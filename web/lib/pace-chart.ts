/** Activity pace charts. The route already chose which facts count. */

import { shortDay } from "./activity.ts";
import { markLabel } from "./plan.ts";
import type { PacePoint, PaceTarget, PaceWeek } from "./types.ts";

export const PACE_COPY = {
  section: "Pace",
  marks: "Marks",
  reps: "Rep targets",
  easy: "Easy pace",
  unit: "s",
  actual: "Actual",
  target: "Target",
} as const;

const MARKS = ["smashing", "on_track", "not_hitting"] as const;
type MarkName = (typeof MARKS)[number];
const MARK_SET = new Set<string>(MARKS);

const ISO = /^(\d{4})-(\d{2})-(\d{2})$/;

const WIDTH = 640;
const HEIGHT = 200;
const SECONDS_LEFT = 120;
const MARKS_LEFT = 158;
const RIGHT = 16;
const TOP = 16;
const BOTTOM = 36;

export type ChartLabel = {
  x: number;
  y: number;
  text: string;
  anchor: "start" | "middle" | "end";
};

export type TimedDot = {
  x: number;
  y: number;
  date: string;
  seconds: number;
  label: string;
};

export type SecondsFigure = {
  width: number;
  height: number;
  left: number;
  right: number;
  top: number;
  bottom: number;
  guides: { y: number }[];
  yLabels: ChartLabel[];
  xLabels: ChartLabel[];
  actualLine: string | null;
  targetLine: string | null;
  actuals: TimedDot[];
  targets: TimedDot[];
};

export type MarkDot = {
  x: number;
  y: number;
  week: number;
  mark: MarkName;
  label: string;
};

export type MarksFigure = {
  width: number;
  height: number;
  left: number;
  right: number;
  top: number;
  bottom: number;
  guides: { y: number }[];
  yLabels: ChartLabel[];
  xLabels: ChartLabel[];
  dots: MarkDot[];
};

type Timed = { date: string; day: number; seconds: number; template_id: string; mark?: string };

function dayOf(date: string): number | null {
  const match = ISO.exec(date);
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const utc = Date.UTC(year, month - 1, day);
  const check = new Date(utc);
  if (check.getUTCFullYear() !== year || check.getUTCMonth() !== month - 1 || check.getUTCDate() !== day) return null;
  return utc;
}

/** Aerobic templates are the easy chart. Other logged seconds are rep times. */
export function easyTemplate(template: unknown): boolean {
  return typeof template === "string" && template.trim().startsWith("aer_");
}

function secondsOf(value: unknown): number | null {
  if (typeof value !== "number" || !Number.isFinite(value) || value <= 0) return null;
  return value;
}

function timedRows(rows: readonly { date?: string; seconds?: number; template_id?: string; mark?: string }[]): Timed[] {
  const found: Timed[] = [];
  for (const row of rows) {
    const date = typeof row.date === "string" ? row.date.trim() : "";
    const day = dayOf(date);
    const seconds = secondsOf(row.seconds);
    if (day === null || seconds === null) continue;
    const template = typeof row.template_id === "string" ? row.template_id.trim() : "";
    const mark = typeof row.mark === "string" && MARK_SET.has(row.mark) ? row.mark : undefined;
    found.push({ date, day, seconds, template_id: template, mark });
  }
  found.sort((a, b) => a.day - b.day || a.seconds - b.seconds);
  return found;
}

export function repSeries(points: readonly PacePoint[], targets: readonly PaceTarget[]) {
  const actuals = timedRows(points).filter((row) => !easyTemplate(row.template_id));
  const prescribed = timedRows(targets).filter((row) => !easyTemplate(row.template_id));
  return { actuals, prescribed, some: actuals.length + prescribed.length > 0 };
}

export function easySeries(points: readonly PacePoint[], targets: readonly PaceTarget[]) {
  const actuals = timedRows(points).filter((row) => easyTemplate(row.template_id));
  const prescribed = timedRows(targets).filter((row) => easyTemplate(row.template_id));
  return { actuals, prescribed, some: actuals.length + prescribed.length > 0 };
}

function secondsText(value: number): string {
  return value.toFixed(1);
}

function domain(values: number[]): { low: number; high: number } {
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min;
  const pad = span === 0 ? Math.max(1, min / 8) : span / 8;
  return { low: min - pad, high: max + pad };
}

function placeX(value: number, first: number, last: number, left: number, plotW: number, alone: boolean): number {
  if (alone || last === first) return left + plotW / 2;
  return left + (plotW * (value - first)) / (last - first);
}

function placeY(value: number, low: number, high: number, top: number, plotH: number): number {
  if (high === low) return top + plotH / 2;
  return top + plotH * (1 - (value - low) / (high - low));
}

function lineOf(dots: TimedDot[]): string | null {
  if (dots.length < 2) return null;
  return dots.map((dot) => `${dot.x.toFixed(1)},${dot.y.toFixed(1)}`).join(" ");
}

function thinLabels(dots: { x: number; text: string }[], y: number): ChartLabel[] {
  if (!dots.length) return [];
  if (dots.length === 1) return [{ x: dots[0].x, y, text: dots[0].text, anchor: "middle" }];
  const picks = [0, dots.length - 1];
  const left = dots[0].x;
  const right = dots[dots.length - 1].x;
  const room = Math.min(6, Math.max(2, Math.floor((right - left) / 72) + 1));
  if (dots.length > 2 && room > 2) {
    const step = (dots.length - 1) / (room - 1);
    for (let index = 1; index < room - 1; index += 1) picks.push(Math.round(index * step));
  }
  const ordered = [...new Set(picks)].sort((a, b) => a - b);
  return ordered.map((index, place) => {
    const anchor = place === 0 ? "start" : place === ordered.length - 1 ? "end" : "middle";
    return { x: dots[index].x, y, text: dots[index].text, anchor } as ChartLabel;
  });
}

function hover(date: string, seconds: number, mark: string | undefined, target: boolean): string {
  const head = target ? `${PACE_COPY.target} ${secondsText(seconds)}` : secondsText(seconds);
  const named = mark ? ` · ${markLabel(mark)}` : "";
  return `${shortDay(date)} · ${head} ${PACE_COPY.unit}${named}`;
}

export function secondsFigure(actuals: readonly Timed[], prescribed: readonly Timed[]): SecondsFigure | null {
  if (!actuals.length && !prescribed.length) return null;
  const all = [...actuals, ...prescribed];
  const { low, high } = domain(all.map((row) => row.seconds));
  const first = Math.min(...all.map((row) => row.day));
  const last = Math.max(...all.map((row) => row.day));
  const left = SECONDS_LEFT;
  const right = WIDTH - RIGHT;
  const plotW = right - left;
  const plotH = HEIGHT - TOP - BOTTOM;
  const alone = all.length === 1;
  const mapDot = (row: Timed, target: boolean): TimedDot => ({
    x: placeX(row.day, first, last, left, plotW, alone),
    y: placeY(row.seconds, low, high, TOP, plotH),
    date: row.date,
    seconds: row.seconds,
    label: hover(row.date, row.seconds, row.mark, target),
  });
  const actualDots = actuals.map((row) => mapDot(row, false));
  const targetDots = prescribed.map((row) => mapDot(row, true));
  const yLabels: ChartLabel[] = [];
  const seen = new Set<string>();
  for (const value of [high, (high + low) / 2, low]) {
    const text = secondsText(value);
    if (seen.has(text)) continue;
    seen.add(text);
    yLabels.push({
      x: left - 8,
      y: placeY(value, low, high, TOP, plotH),
      text,
      anchor: "end",
    });
  }
  const labeled = [...actualDots, ...targetDots].sort((a, b) => a.x - b.x);
  const xSource: { x: number; text: string }[] = [];
  for (const dot of labeled) {
    const previous = xSource[xSource.length - 1];
    if (previous && Math.abs(previous.x - dot.x) < 1) continue;
    xSource.push({ x: dot.x, text: shortDay(dot.date) });
  }
  return {
    width: WIDTH,
    height: HEIGHT,
    left,
    right,
    top: TOP,
    bottom: HEIGHT - BOTTOM,
    guides: yLabels.map((label) => ({ y: label.y })),
    yLabels,
    xLabels: thinLabels(xSource, HEIGHT - 12),
    actualLine: lineOf(actualDots),
    targetLine: lineOf(targetDots),
    actuals: actualDots,
    targets: targetDots,
  };
}

function isMark(value: string): value is MarkName {
  return MARK_SET.has(value);
}

export function marksFigure(weeks: readonly PaceWeek[]): MarksFigure | null {
  const rows: { week: number; mark: MarkName }[] = [];
  const seen = new Set<number>();
  for (const row of weeks) {
    const week = row?.week;
    const mark = row?.mark;
    if (typeof week !== "number" || !Number.isInteger(week) || week < 1) continue;
    if (typeof mark !== "string" || !isMark(mark) || seen.has(week)) continue;
    seen.add(week);
    rows.push({ week, mark });
  }
  if (!rows.length) return null;
  rows.sort((a, b) => a.week - b.week);
  const present = MARKS.filter((mark) => rows.some((row) => row.mark === mark));
  const left = MARKS_LEFT;
  const right = WIDTH - RIGHT;
  const plotW = right - left;
  const plotH = HEIGHT - TOP - BOTTOM;
  const yOf = (mark: MarkName) => {
    const index = present.indexOf(mark);
    if (present.length <= 1) return TOP + plotH / 2;
    return TOP + (plotH * index) / (present.length - 1);
  };
  const first = rows[0].week;
  const last = rows[rows.length - 1].week;
  const alone = rows.length === 1;
  const dots: MarkDot[] = rows.map((row) => ({
    x: placeX(row.week, first, last, left, plotW, alone),
    y: yOf(row.mark),
    week: row.week,
    mark: row.mark,
    label: `Week ${row.week} · ${markLabel(row.mark)}`,
  }));
  return {
    width: WIDTH,
    height: HEIGHT,
    left,
    right,
    top: TOP,
    bottom: HEIGHT - BOTTOM,
    guides: present.map((mark) => ({ y: yOf(mark) })),
    yLabels: present.map((mark) => ({
      x: left - 8,
      y: yOf(mark),
      text: markLabel(mark),
      anchor: "end" as const,
    })),
    xLabels: thinLabels(
      dots.map((dot) => ({ x: dot.x, text: String(dot.week) })),
      HEIGHT - 12,
    ),
    dots,
  };
}

export function paceVisible(
  body: { points?: readonly PacePoint[] | null; weeks?: readonly PaceWeek[] | null; targets?: readonly PaceTarget[] | null } | null,
): boolean {
  if (!body) return false;
  const points = Array.isArray(body.points) ? body.points : [];
  const weeks = Array.isArray(body.weeks) ? body.weeks : [];
  const targets = Array.isArray(body.targets) ? body.targets : [];
  return marksFigure(weeks) !== null || repSeries(points, targets).some || easySeries(points, targets).some;
}

const BANNED = ["score", "grade", "percent", "probability", "readiness"];

export function paceCopyText(): string {
  return Object.values(PACE_COPY).join(" ");
}

export function mentionsBan(text: string): string | null {
  const folded = text.toLowerCase();
  return BANNED.find((word) => folded.includes(word)) || null;
}
