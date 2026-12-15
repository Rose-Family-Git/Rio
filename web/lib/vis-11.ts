/** VIS-11. One primary per Home state, the phase as a sentence, and a concrete day line. */

export type PhaseDay = {
  day?: string;
  short?: string;
  role?: string;
};

const ROLE_ORDER = ["hard", "easy", "long", "race", "off"] as const;
const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const SHORTS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function dayName(day: PhaseDay): string {
  const full = (day.day || "").trim();
  if (full) return full;
  return (day.short || "").trim();
}

function dayIndex(name: string): number {
  const full = WEEKDAYS.indexOf(name);
  if (full >= 0) return full;
  const short = SHORTS.indexOf(name);
  return short >= 0 ? short : 99;
}

function joinDays(days: string[]): string {
  if (days.length === 1) return days[0];
  if (days.length === 2) return `${days[0]} and ${days[1]}`;
  return `${days.slice(0, -1).join(", ")}, and ${days[days.length - 1]}`;
}

function sentence(text: string): string {
  const value = text.trim();
  if (!value) return "";
  return /[.!?]$/.test(value) ? value : `${value}.`;
}

/**
 * The phase sentences. The panel focus wins. Otherwise the name after
 * "Phase N —", so the label and the sentence stay different strings.
 */
export function phaseSentence(focus: string | undefined, line: string | undefined): string {
  const told = (focus || "").trim();
  if (told) return sentence(told);
  const label = (line || "").trim();
  const named = label.match(/^Phase\s+\d+\s+[—–-]\s+(.+)$/);
  const name = (named ? named[1] : label).trim();
  if (!name || name === "—") return "";
  return sentence(name);
}

/** The hero tile keeps the first sentence. The card can show the rest. */
export function phaseStat(focus: string | undefined, line: string | undefined): string {
  const full = phaseSentence(focus, line);
  const cut = full.match(/^.+?[.!?](?:\s|$)/);
  return (cut ? cut[0] : full).trim();
}

/** Day-role lines. The grammar matches ui/insights.py `_role_sentences`. */
export function dayRoleSentences(days: readonly PhaseDay[] | undefined): string[] {
  const groups = new Map<string, string[]>();
  for (const day of days || []) {
    const role = (day.role || "").trim();
    const name = dayName(day);
    if (!name || !ROLE_ORDER.includes(role as (typeof ROLE_ORDER)[number])) continue;
    const list = groups.get(role) || [];
    list.push(name);
    groups.set(role, list);
  }
  const lines: string[] = [];
  for (const role of ROLE_ORDER) {
    const names = (groups.get(role) || []).slice().sort((a, b) => dayIndex(a) - dayIndex(b) || a.localeCompare(b));
    if (!names.length) continue;
    const list = joinDays(names);
    const singular = names.length === 1;
    if (role === "hard") lines.push(`${list} ${singular ? "is" : "are"} hard.`);
    else if (role === "easy") lines.push(`${list} ${singular ? "is" : "are"} easy.`);
    else if (role === "long") lines.push(`${list} ${singular ? "is" : "are"} the long run.`);
    else if (role === "race") lines.push(singular ? `${list} is the race.` : `${list} are races.`);
    else lines.push(`${list} ${singular ? "is" : "are"} off.`);
  }
  return lines;
}

/** The day card states the weekday and the work. A dash stays off this line. */
export function workoutCardLine(day: string | undefined, work: string | undefined): string {
  const name = (day || "").trim();
  const job = (work || "").trim();
  if (!name || !job || job === "—") return "";
  if (job === "Rest day") return `${name} is a rest day.`;
  return sentence(`${name} is ${job}`);
}

export type HomeAction = "retry" | "review" | "workout" | "generate" | "heart" | "none";

/** The one Home action. A load error wins, then the review ask, then the season. */
export function homeAction(input: {
  error: boolean;
  review: boolean;
  broken: boolean;
  hasSeason: boolean;
  hasNext: boolean;
  heartPrompt: boolean;
}): HomeAction {
  if (input.error) return "retry";
  if (input.review) return "review";
  if (input.broken) return input.heartPrompt ? "heart" : "none";
  if (!input.hasSeason) return "generate";
  if (input.hasNext) return "workout";
  if (input.heartPrompt) return "heart";
  return "none";
}

/**
 * Race day keeps the gold primary. Review and retry demote every other control.
 * The matching action is the only other primary.
 */
export function controlClass(action: HomeAction, which: "workout" | "generate" | "heart", race = false): string {
  if (which === "workout" && race && action !== "retry") return "rio-primary rio-race-button";
  if (action === "review" || action === "retry" || action === "none") return "rio-secondary";
  if (action === which) return "rio-primary";
  return "rio-secondary";
}
