import { weekdayName } from "./plan.ts";
import { acceptPostelKey, postelSecondsToken } from "./postel-time.ts";

/** Session page copy and the result boxes. Pace stays on GET /sessions.

Easy-day warm-up matches engines/warmup.py. The same session always gets the same notes.
 */

export type SessionKind = "easy" | "long" | "race" | "quality" | "rest";

export type SessionPurpose = "build" | "recover" | "sharpen";

const PURPOSE_WORD: Record<SessionPurpose, string> = {
  build: "Build",
  recover: "Recover",
  sharpen: "Sharpen",
};

/** The word the server already chose. This file does not pick a purpose. */
export function purposeWord(purpose: string | null | undefined): string {
  if (purpose === "build" || purpose === "recover" || purpose === "sharpen") return PURPOSE_WORD[purpose];
  return "";
}

export type PrepBlock = {
  title: string;
  lines?: readonly string[];
  lead?: readonly string[];
  groups?: readonly (readonly string[])[];
  minutes?: number;
  reason_code?: string;
};

const RACE_ID = "rr_800_r0_x1";

const COOLDOWN: PrepBlock = {
  title: "Cool-down",
  lead: ["1 easy lap, then seated stretches for the full lower body:"],
  groups: [
    [
      "Seated forward fold",
      "Seated figure-four each side",
      "Seated straddle",
      "Seated hip-flexor each side",
      "Seated calf stretch each side",
      "Seated hamstring each side",
      "Lying spinal twist each side",
    ],
  ],
};

const CORE: PrepBlock = {
  title: "Core",
  lead: ["3 rounds of:"],
  groups: [
    [
      "Plank",
      "Side plank each side",
      "Dead bug each side",
      "Bird-dog each side",
      "Glute bridge",
      "Bicycle crunch each side",
      "Reverse crunch",
      "Split-lunge jumps (low volume)",
    ],
  ],
};

const EASY_WARM: PrepBlock = {
  title: "Warm-up",
  lines: ["3–5 min easy jog"],
  lead: ["Then leg swings and a few light stretches:"],
  groups: [["Lateral leg swings", "Walking quad stretch", "Hamstring sweeps", "Easy calf stretch each side"]],
};

const FULL_WARM: PrepBlock = {
  title: "Warm-up",
  lead: ["Active drills (20–30 m each):", "Dynamic drills (20–30 m each):", "Then:"],
  groups: [
    [
      "Arm swings forward and reverse",
      "Walking quad stretch",
      "Hamstring sweeps",
      "Lateral leg swings",
      "Alternating knee drops",
      "Rocking adductor stretch",
    ],
    ["A-skips", "B-skips", "Knee buffs", "Straight-leg bounds", "Lateral skips"],
    ["4 × 100 m strides with walk-back"],
  ],
};

const PRE_WARM: PrepBlock = {
  title: "Pre-warm-up",
  lines: ["1 × 800 m easy"],
};

/** Full warm-up. Easy days use prepFor instead. */
export const PREP = [PRE_WARM, FULL_WARM, COOLDOWN, CORE] as const;

type KindSession = {
  template_id?: string;
  day_of_week?: string;
  reason_codes?: readonly string[];
} | null | undefined;

function longLadder(template: string): boolean {
  const match = /^aer_(\d+)_r0_x1$/.exec(template);
  if (!match) return false;
  const meters = Number(match[1]);
  return meters >= 5000 && meters <= 20000 && meters % 500 === 0;
}

/** Same rule as engines/bike.py day_kind. */
export function sessionKind(session: KindSession): SessionKind {
  if (!session) return "rest";
  const template = (session.template_id || "").trim();
  if (!template) return "rest";
  if (template === RACE_ID) return "race";
  const codes = session.reason_codes || [];
  const dow = (session.day_of_week || "").trim();
  // The taper's short weekend run is easy running, not the long-run day.
  if (codes.includes("taper_volume") && template.startsWith("aer_")) return "easy";
  const longCoded = codes.includes("weekly_aerobic_long_run") || longLadder(template);
  if (dow === "Saturday" && longCoded) return "long";
  if (template.startsWith("aer_") || codes.includes("extra_easy_day")) return "easy";
  return "quality";
}

const RACE_WARMUP_REASON = "race_warmup_blocks";

/** The race-day countdown. Same blocks as engines/warmup.py race_warmup_blocks. */
function racePrep(): PrepBlock[] {
  return [
    {
      title: "45 min before",
      minutes: 45,
      reason_code: RACE_WARMUP_REASON,
      lines: ["Easy jog, about 10–15 min. Stay relaxed."],
    },
    {
      title: "30 min before",
      minutes: 30,
      reason_code: RACE_WARMUP_REASON,
      lead: (FULL_WARM.lead ?? []).slice(0, 2),
      groups: (FULL_WARM.groups ?? []).slice(0, 2),
    },
    {
      title: "20 min before",
      minutes: 20,
      reason_code: RACE_WARMUP_REASON,
      lines: ["4 × 100 m strides with walk-back. Let the last two build."],
    },
    {
      title: "12 min before",
      minutes: 12,
      reason_code: RACE_WARMUP_REASON,
      lines: ["Spikes on. 2 × 60 m at race feel, then walk back."],
    },
    {
      title: "5 min before",
      minutes: 5,
      reason_code: RACE_WARMUP_REASON,
      lines: ["Walk to the line. Stay loose. No more strides."],
    },
    { ...COOLDOWN, reason_code: RACE_WARMUP_REASON },
  ];
}

/** Easy runs: a short jog, leg swings, and a few light stretches. No drills, no strides. */
export function prepFor(session: KindSession): PrepBlock[] {
  const kind = sessionKind(session);
  if (kind === "easy") return [EASY_WARM, COOLDOWN, CORE];
  if (kind === "race") return racePrep();
  return [PRE_WARM, FULL_WARM, COOLDOWN, CORE];
}

const OUTCOME: Record<string, string> = {
  not_hitting: "Behind",
  on_track: "On track",
  smashing: "Ahead",
};

export function sessionHref(next: string | null | undefined): string {
  if (typeof next === "string" && /^\d{4}-\d{2}-\d{2}$/.test(next)) return `/session?date=${next}`;
  return "/session";
}

/** When Start session opens tomorrow, name that day. */
export function tomorrowLabel(today: string, day: string): string {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(today) || !/^\d{4}-\d{2}-\d{2}$/.test(day)) return "";
  const start = Date.parse(`${today}T00:00:00Z`);
  const next = Date.parse(`${day}T00:00:00Z`);
  if (!Number.isFinite(start) || !Number.isFinite(next) || next - start !== 86_400_000) return "";
  const weekday = weekdayName(day);
  return weekday ? `Tomorrow · ${weekday}` : "";
}

const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;

/** Weekday and date from the URL, before the session request returns. */
export function sessionDateHeading(date: string): { title: string; range: string } {
  const text = (date || "").trim();
  if (!ISO_DAY.test(text)) return { title: "Session", range: "" };
  const title = weekdayName(text);
  if (!title) return { title: "Session", range: "" };
  return { title, range: text };
}

/** One format line for the rep boxes. The example is the first target. */
export function timeFormatLine(targets: readonly string[] | null | undefined): string {
  const sample = (targets || []).map((item) => item.trim()).find((item) => item.length > 0) || "71.2";
  return `Seconds, like ${sample}.`;
}

/** The next planned day from a season payload, or the last day when the season is over. */
export function nextSessionDate(season: { today?: string; plan?: { sessions?: { date?: string }[] } } | null): string | null {
  const today = season?.today || "";
  const days = (season?.plan?.sessions || [])
    .map((row) => row.date || "")
    .filter((day) => /^\d{4}-\d{2}-\d{2}$/.test(day))
    .sort();
  if (!days.length) return null;
  return days.find((day) => !today || day >= today) || days[days.length - 1];
}

export function timeToken(value: string): string | null {
  return postelSecondsToken(value);
}

export function filledTimes(values: string[]): string {
  return values
    .map((value) => timeToken(value))
    .filter((item): item is string => item !== null)
    .join(", ");
}

/** A keystroke that is not part of a time is ignored. A clock and a unit phrase are. */
export function acceptTimeKey(current: string, next: string): string {
  return acceptPostelKey(current, next);
}

export function slotsFrom(values: string[]): (number | null)[] {
  return values.map((value) => {
    const token = timeToken(value);
    return token === null ? null : Number(token);
  });
}

export function fitSlots(times: (number | null)[] | undefined, count: number): string[] {
  const slots = Array.from({ length: count }, () => "");
  (times || []).slice(0, count).forEach((value, index) => {
    if (typeof value === "number" && Number.isFinite(value) && value > 0) slots[index] = String(value);
  });
  return slots;
}

export function confirmCopy(kind: "result" | "workout"): string {
  if (kind === "result") return "Confirm this result before the plan changes.";
  return "Confirm this workout before the plan changes.";
}

export function watchlessSummary(saved: { mark?: string; text?: string } | null | undefined): string {
  const parts = ["Completed"];
  const label = saved?.mark ? OUTCOME[saved.mark] : "";
  if (label) parts.push(label);
  const text = (saved?.text || "").trim();
  if (text) parts.push(text);
  return parts.join(" · ");
}
