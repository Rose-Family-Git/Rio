/**
 * A support-session log. One part, one line per exercise.
 * The sentences match api/support_store.py. The server stores the reason code.
 */

export type SupportMeasure = "reps" | "seconds";

export type SupportExercise = {
  id: string;
  name: string;
  dose: string;
  measure: SupportMeasure;
};

export type SupportDraft = {
  sets: string;
  amount: string;
  load: string;
  measure: SupportMeasure;
};

export type SupportResult = {
  id: string;
  sets: number;
  load: number;
  reps?: number;
  seconds?: number;
};

export type SupportSession = {
  day: string;
  part: string;
  items: { id: string }[];
  result: SupportResult[];
  reason_code?: string;
  ontology_version?: string;
  created_at?: string;
};

export type SupportState = {
  today: string;
  sessions: SupportSession[];
};

export type SupportWrite = {
  part: string;
  day: string;
  items: { id: string }[];
  result: SupportResult[];
};

export type SupportRowInput = {
  id: string;
  measure: SupportMeasure;
  sets: string;
  amount: string;
  load: string;
};

export const SUPPORT_LOG_TITLE = "Log this session";
export const SUPPORT_SAVE = "Save support log";
export const SUPPORT_NOTE =
  "Sets, reps or seconds, and load for each exercise. Bodyweight is 0. This does not change your pace.";
export const SUPPORT_LOGGED = "Logged";
export const SETS_LABEL = "Sets";
export const REPS_LABEL = "Reps";
export const SECONDS_LABEL = "Seconds";
export const LOAD_LABEL = "Load";

const ID = /^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$/;
const DAY = /^(\d{4})-(\d{2})-(\d{2})$/;
const MAX_EXERCISES = 24;
const MAX_SETS = 30;
const MAX_REPS = 200;
const MAX_SECONDS = 3600;
const MAX_LOAD = 1000;

export function isSupportId(value: string): boolean {
  return ID.test(value);
}

/** A stable exercise id for a library name. Stretch rows use this. Injury and core already have ids. */
export function supportSlug(name: string): string {
  const slug = name
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/&/g, " and ")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  const cut = slug.slice(0, 40).replace(/-+$/g, "");
  return cut || slug.slice(0, 40);
}

export function doseMeasure(dose: string): SupportMeasure {
  if (/\d\s*s\b/i.test(dose) || /\bsecs?\b/i.test(dose) || /\bseconds?\b/i.test(dose)) return "seconds";
  return "reps";
}

/** A starting line from the prescribed dose. Distance stays blank so the runner types the count. Load stays blank. */
export function doseDraft(dose: string): { sets: string; amount: string; measure: SupportMeasure } {
  const measure = doseMeasure(dose);
  const pair = /(\d+)\s*[x×]\s*(\d+)/i.exec(dose);
  if (pair) {
    const after = dose.slice(pair.index + pair[0].length);
    if (measure === "reps" && /^\s*m\b/i.test(after)) return { sets: pair[1], amount: "", measure };
    return { sets: pair[1], amount: pair[2], measure };
  }
  const first = /(\d+)/.exec(dose);
  if (measure === "seconds") return { sets: "1", amount: first?.[1] ?? "", measure };
  if (/\d\s*m\b/i.test(dose)) return { sets: "1", amount: "", measure: "reps" };
  return { sets: first ? "1" : "", amount: first?.[1] ?? "", measure: "reps" };
}

export function toSupportExercise(row: { id: string; name: string; dose: string }): SupportExercise {
  return { id: row.id, name: row.name, dose: row.dose, measure: doseMeasure(row.dose) };
}

export function draftsFor(exercises: readonly SupportExercise[]): Record<string, SupportDraft> {
  const fields: Record<string, SupportDraft> = {};
  for (const exercise of exercises) {
    const draft = doseDraft(exercise.dose);
    fields[exercise.id] = { sets: draft.sets, amount: draft.amount, load: "", measure: exercise.measure };
  }
  return fields;
}

export function draftsFromSession(
  exercises: readonly SupportExercise[],
  session: SupportSession,
): Record<string, SupportDraft> {
  const saved = new Map(session.result.map((row) => [row.id, row]));
  const fields = draftsFor(exercises);
  for (const exercise of exercises) {
    const row = saved.get(exercise.id);
    if (!row) continue;
    const measure: SupportMeasure =
      typeof row.seconds === "number" && typeof row.reps !== "number"
        ? "seconds"
        : typeof row.reps === "number"
          ? "reps"
          : exercise.measure;
    const amount = measure === "seconds" ? row.seconds : row.reps;
    fields[exercise.id] = {
      sets: String(row.sets),
      amount: typeof amount === "number" ? String(amount) : "",
      load: String(row.load),
      measure,
    };
  }
  return fields;
}

function realDay(value: string): boolean {
  const match = DAY.exec(value);
  if (!match) return false;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const date = new Date(Date.UTC(year, month - 1, day));
  return date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
}

function whole(text: string, max: number): number | null {
  const trimmed = text.trim();
  if (!/^\d+$/.test(trimmed)) return null;
  const value = Number(trimmed);
  if (!Number.isSafeInteger(value) || value < 1 || value > max) return null;
  return value;
}

function loadNumber(text: string): number | null {
  const trimmed = text.trim();
  if (!/^\d+(\.\d+)?$/.test(trimmed)) return null;
  const value = Number(trimmed);
  if (!Number.isFinite(value) || value < 0 || value > MAX_LOAD) return null;
  return value;
}

/** A body POST /support accepts, or the same sentence the route returns. */
export function supportSessionBody(input: {
  part: string;
  day: string;
  rows: readonly SupportRowInput[];
}): { ok: true; body: SupportWrite } | { ok: false; error: string } {
  const part = input.part.trim();
  if (!isSupportId(part)) return { ok: false, error: "Name the part with lowercase letters, digits, and hyphens." };
  const day = input.day.trim();
  if (!realDay(day)) return { ok: false, error: "Enter the day as YYYY-MM-DD." };
  if (input.rows.length === 0 || input.rows.length > MAX_EXERCISES) {
    return { ok: false, error: "Log every exercise in the list." };
  }
  const items: { id: string }[] = [];
  const result: SupportResult[] = [];
  const seen = new Set<string>();
  for (const row of input.rows) {
    const id = row.id.trim();
    if (!isSupportId(id)) return { ok: false, error: "Name each exercise with lowercase letters, digits, and hyphens." };
    if (seen.has(id)) return { ok: false, error: "Each exercise is logged once." };
    seen.add(id);
    const sets = whole(row.sets, MAX_SETS);
    if (sets === null) return { ok: false, error: "Enter the sets for each exercise." };
    const amount = whole(row.amount, row.measure === "seconds" ? MAX_SECONDS : MAX_REPS);
    if (amount === null) {
      return {
        ok: false,
        error: row.measure === "seconds" ? "Enter the seconds for each exercise." : "Enter the reps for each exercise.",
      };
    }
    const load = loadNumber(row.load);
    if (load === null || row.load.trim() === "") return { ok: false, error: "Enter the load for each exercise." };
    items.push({ id });
    if (row.measure === "seconds") result.push({ id, sets, seconds: amount, load });
    else result.push({ id, sets, reps: amount, load });
  }
  return { ok: true, body: { part, day, items, result } };
}

export function loggedLine(name: string, row: SupportResult): string {
  const sets = row.sets === 1 ? "1 set" : `${row.sets} sets`;
  const work =
    typeof row.seconds === "number"
      ? row.seconds === 1
        ? "1 second"
        : `${row.seconds} seconds`
      : row.reps === 1
        ? "1 rep"
        : `${row.reps ?? 0} reps`;
  return `${name}: ${sets}, ${work}, load ${row.load}`;
}
