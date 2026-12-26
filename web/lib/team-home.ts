/** Display rules for the coach Team home. Layout only. No model, no new mark. */

import { areaById, levelOn } from "./injury-content.ts";
import { addDays, displayDistance, formatDate, markLabel } from "./plan.ts";
import { REGIONS } from "./stretch-content.ts";

export const HEALTH_OFF = [
  "Heart rate is off.",
  "Injuries are off.",
  "Recovery routines are off.",
] as const;

const BANNED = new Set(["score", "probability", "readiness", "readiness_score"]);
const MARKS = new Set(["on_track", "not_hitting", "smashing"]);
const ISO = /^(\d{4})-(\d{2})-(\d{2})$/;
const TEMPLATE = /^[A-Za-z]+_(?:(?:py|up)_)?(\d+)(?:to\d+)?_r(\d+)_x(\d+)$/;

export type ShareFlags = {
  plan: boolean;
  results: boolean;
  health: boolean;
};

export type RosterFlags = {
  missed_hard: boolean;
  no_runs_7d: boolean;
};

export type RosterAthlete = {
  athlete_id: string;
  display_name: string;
  mark: string | null;
  flags: RosterFlags;
  share: ShareFlags;
};

export type CoachRoster = {
  team_id: string;
  strava_note: string;
  reason_code: string;
  athletes: RosterAthlete[];
};

export type CoachRep = {
  date: string;
  template_id?: string;
  numbers?: number[];
  kind?: string;
  mark?: string;
  target?: number;
  actual?: number;
};

export type CoachRun = {
  date: string;
  distance_m: number;
  elapsed_seconds: number;
  reason_code?: string;
  ontology_version?: string;
};

export type CoachSession = {
  date: string;
  weekday?: string | null;
  template_id: string;
  reason_codes?: string[];
  target_outcome?: string | null;
};

export type HeartZone = {
  zone: number | null;
  key: string;
  name: string;
  low_bpm: number | null;
  high_bpm: number | null;
};

export type CoachHealth = {
  heart_rate: {
    resting_hr: number | null;
    max_hr: number | null;
    no_monitor: boolean;
    zones: HeartZone[] | null;
  } | null;
  injury_areas: { area_id: string; anchor_on: string; level: number }[];
  injury_completions: { done_on: string; block_id: string }[];
  sore_spots: {
    region: string;
    severity: string;
    started_on: string;
    check_in_on: string;
    cleared: boolean;
  }[];
};

export type CoachAthlete = {
  team_id: string;
  athlete_id: string;
  display_name: string;
  strava_note: string;
  mark: string | null;
  flags: RosterFlags;
  share: ShareFlags;
  sessions?: CoachSession[];
  reps?: CoachRep[];
  runs?: CoachRun[];
  health?: CoachHealth;
};

export type TeamNotice = {
  id: string;
  at: string;
  reason_code: string;
  body: string;
};

export type TeamMine = {
  teams: { team_id: string }[];
  reason_code?: string;
  notices?: TeamNotice[];
};

export type TeamInvite = {
  team_id: string;
  code: string;
  expires_at: string;
  reason_code: string;
};

export type RepRow = {
  rep: string;
  target: string;
  actual: string;
  rest: string;
};

export type RepTable = {
  key: string;
  title: string;
  when: string;
  mark: string;
  rows: RepRow[];
};

export type RunRow = {
  date: string;
  distance: string;
  time: string;
  pace: string;
};

const regionLabel = new Map(REGIONS.map((region) => [region.id, region.label]));

/** Drop banned keys before anything is drawn. */
export function withoutScores<T>(value: T): T {
  if (value === undefined) return value;
  const text = JSON.stringify(value, (key, item) => (BANNED.has(key) ? undefined : item));
  if (text === undefined) return value;
  return JSON.parse(text) as T;
}

export function markText(mark: unknown): string {
  if (typeof mark !== "string" || !MARKS.has(mark)) return "—";
  return markLabel(mark);
}

export function flagLabels(flags: Partial<RosterFlags> | null | undefined): string[] {
  const labels: string[] = [];
  if (flags?.missed_hard === true) labels.push("Missed a hard day");
  if (flags?.no_runs_7d === true) labels.push("No runs in 7 days");
  return labels;
}

function parseIso(iso: string): Date | null {
  const match = ISO.exec(iso);
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const date = new Date(Date.UTC(year, month - 1, day));
  if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) return null;
  return date;
}

/** Sunday through Saturday, the same week the activity list uses. */
export function weekBounds(today: string): { start: string; end: string } | null {
  const date = parseIso(today);
  if (!date) return null;
  const start = addDays(today, -date.getUTCDay());
  return { start, end: addDays(start, 6) };
}

export function weekTitle(start: string, end: string, dateFormat: string): string {
  return `${formatDate(start, dateFormat)} – ${formatDate(end, dateFormat)}`;
}

function distanceName(meters: number): string {
  if (!Number.isFinite(meters) || meters <= 0) return "—";
  if (meters >= 1000) {
    const km = meters / 1000;
    return Math.abs(km - Math.round(km)) < 1e-9 ? `${Math.round(km)} km` : `${km.toFixed(1)} km`;
  }
  return `${Math.round(meters)} m`;
}

export function workoutLabel(templateId: string, reasonCodes?: readonly string[]): string {
  const id = templateId.trim();
  const match = TEMPLATE.exec(id);
  if (!match) return "Workout";
  const meters = Number(match[1]);
  const reps = Number(match[3]);
  if (!Number.isFinite(meters) || !Number.isFinite(reps) || reps < 1) return "Workout";
  if (reps === 1 && id.startsWith("rr_")) return `${distanceName(meters)} race`;
  if (reps === 1 && id.startsWith("aer_")) {
    const codes = reasonCodes || [];
    const long = codes.includes("weekly_aerobic_long_run") && !codes.includes("taper_volume");
    return `${long ? "Long" : "Easy"} ${distanceName(meters)}`;
  }
  return `${reps} × ${meters} m`;
}

function plannedRest(templateId: string): string {
  const match = TEMPLATE.exec(templateId.trim());
  if (!match) return "—";
  const rest = Number(match[2]);
  if (!Number.isFinite(rest) || rest <= 0) return "—";
  return secondsLabel(rest);
}

function secondsLabel(value: number): string {
  if (!Number.isFinite(value) || value <= 0) return "—";
  const shown = Math.round(value * 10) / 10;
  if (shown >= 60) {
    const minutes = Math.floor(shown / 60);
    const rest = Math.round((shown - minutes * 60) * 10) / 10;
    const restText = Number.isInteger(rest) ? String(rest).padStart(2, "0") : rest.toFixed(1).padStart(4, "0");
    return `${minutes}:${restText}`;
  }
  return Number.isInteger(shown) ? `${shown.toFixed(0)} s` : `${shown.toFixed(1)} s`;
}

function implausibleRep(seconds: number, meters: number | null, target: number | null): boolean {
  if (!Number.isFinite(seconds) || seconds <= 0) return false;
  if (meters != null && meters > 0) {
    const pace = seconds / meters;
    if (pace > 2.0 || pace < 0.08) return true;
  }
  if (target != null && target > 0 && (seconds > target * 4 || seconds < target * 0.4)) return true;
  return false;
}

function templateMeters(templateId: string): number | null {
  const match = TEMPLATE.exec(templateId.trim());
  if (!match) return null;
  const meters = Number(match[1]);
  return Number.isFinite(meters) && meters > 0 ? meters : null;
}

function repCount(templateId: string, numbers: number[]): number {
  const match = TEMPLATE.exec(templateId.trim());
  const fromId = match ? Number(match[3]) : 0;
  if (numbers.length > 1) return numbers.length;
  if (fromId > 1 && numbers.length === fromId) return fromId;
  return Math.max(numbers.length, 1);
}

export function repTables(reps: readonly CoachRep[] | undefined, units: string, dateFormat: string): RepTable[] {
  const tables: RepTable[] = [];
  for (const rep of reps || []) {
    if (!ISO.test(rep.date || "")) continue;
    const template = (rep.template_id || "").trim();
    const numbers = (rep.numbers || []).filter((item) => typeof item === "number" && Number.isFinite(item));
    const kind = rep.kind === "distance" || rep.kind === "pace" || rep.kind === "stored" || rep.kind === "check" ? rep.kind : "";
    const rest = plannedRest(template);
    const count = repCount(template, numbers);
    const meters = templateMeters(template);
    const targetSeconds = typeof rep.target === "number" ? rep.target : null;
    const check = kind === "check";
    const rows: RepRow[] = [];
    if (kind === "distance") {
      const target = typeof rep.target === "number" ? distanceName(rep.target) : "—";
      const actual = typeof rep.actual === "number" ? distanceName(rep.actual) : numbers[0] != null ? distanceName(numbers[0]) : "—";
      rows.push({ rep: "1", target, actual, rest });
    } else if (numbers.length > 0) {
      const target =
        (kind === "pace" || kind === "stored" || kind === "check") && typeof rep.target === "number"
          ? secondsLabel(rep.target)
          : "—";
      const shown = numbers.slice(0, count);
      shown.forEach((value, index) => {
        const bogus = check || implausibleRep(value, meters, targetSeconds);
        rows.push({
          rep: String(index + 1),
          target,
          actual: bogus ? "Check this time" : secondsLabel(value),
          rest,
        });
      });
    } else if (typeof rep.actual === "number") {
      const bogus = check || implausibleRep(rep.actual, meters, targetSeconds);
      rows.push({
        rep: "1",
        target:
          (kind === "pace" || kind === "stored" || kind === "check") && typeof rep.target === "number"
            ? secondsLabel(rep.target)
            : "—",
        actual: bogus ? "Check this time" : secondsLabel(rep.actual),
        rest,
      });
    }
    if (!rows.length) continue;
    tables.push({
      key: `${rep.date}-${template}-${tables.length}`,
      title: workoutLabel(template),
      when: formatDate(rep.date, dateFormat),
      mark: kind === "check" ? "Check this time" : markText(rep.mark),
      rows,
    });
  }
  return tables;
}

function clock(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds <= 0) return "—";
  const whole = Math.round(seconds);
  const minutes = Math.floor(whole / 60);
  const rest = whole % 60;
  return `${minutes}:${String(rest).padStart(2, "0")}`;
}

function paceClock(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds <= 0) return "—";
  const whole = Math.round(seconds);
  const minutes = Math.floor(whole / 60);
  const rest = whole % 60;
  return `${minutes}:${String(rest).padStart(2, "0")}`;
}

export function runDistance(meters: number, units: string): string {
  if (!Number.isFinite(meters) || meters <= 0) return "—";
  return displayDistance(`${Math.round(meters)} m`, units) || "—";
}

export function runPace(meters: number, elapsed: number, units: string): string {
  if (!Number.isFinite(meters) || meters <= 0 || !Number.isFinite(elapsed) || elapsed <= 0) return "—";
  const per = units === "km" ? elapsed / (meters / 1000) : elapsed / (meters / 1609.344);
  const clocked = paceClock(per);
  if (clocked === "—") return "—";
  return units === "km" ? `${clocked} /km` : `${clocked} /mi`;
}

/** Hand-logged runs whose date sits in the week that contains today. */
export function runsThisWeek(runs: readonly CoachRun[] | undefined, today: string, units: string, dateFormat: string): RunRow[] {
  const bounds = weekBounds(today);
  if (!bounds) return [];
  return (runs || [])
    .filter((run) => ISO.test(run.date) && run.date >= bounds.start && run.date <= bounds.end)
    .slice()
    .sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0))
    .map((run) => ({
      date: formatDate(run.date, dateFormat),
      distance: runDistance(run.distance_m, units),
      time: clock(run.elapsed_seconds),
      pace: runPace(run.distance_m, run.elapsed_seconds, units),
    }));
}

export function areaLabel(areaId: string): string {
  return areaById(areaId)?.label || areaId.replaceAll("-", " ");
}

export function levelLabel(level: number): string {
  const name = levelOn(level, "2000-01-01", "2000-01-01");
  if (name === "medium") return "Medium";
  if (name === "hard") return "Hard";
  return "Easy";
}

export function regionName(region: string): string {
  return regionLabel.get(region) || region.replaceAll("-", " ");
}

export function severityLabel(severity: string): string {
  if (severity === "mild") return "Mild";
  if (severity === "moderate") return "Moderate";
  if (severity === "sharp") return "Sharp";
  return "";
}

export function blockLabel(blockId: string): string {
  if (blockId === "general") return "General prevention";
  return areaLabel(blockId);
}

export function inviteExpiry(value: string, dateFormat: string): string {
  const day = value.slice(0, 10);
  if (!ISO.test(day)) return "—";
  const time = /^(\d{2}:\d{2})/.exec(value.slice(11));
  const date = formatDate(day, dateFormat);
  return time ? `${date} ${time[1]} UTC` : date;
}

export function unitsOf(value: unknown): "km" | "miles" {
  return value === "km" ? "km" : "miles";
}

export function dateFormatOf(value: unknown): string {
  return value === "short" ? "short" : "iso";
}
