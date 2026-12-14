/** Coach dialog writes. A workout off the allowed list is not sent. */

import { workoutLabel } from "./team-home.ts";

/** Sentences the API and the coach notes already use. */
export const COPY = {
  exerciseLead: "Place an exercise from the frozen menu.",
  athleteLogs: "The athlete logs that exercise.",
  mainPendingNote: "A main race stays pending until the athlete accepts.",
  eventStored: "A smaller race or a calendar event is stored immediately.",
  rioSetsPace: "Rio sets the pace.",
  notAllowed: "That workout is not on the list for that day.",
  dayDone: "That day is already done.",
  notOnMenu: "That exercise is not on the menu.",
  dateRequired: "Use a calendar date.",
  nameRequired: "Name the race or event.",
  kindRequired: "Send a race or an event.",
  mainPending: "A main race is already pending.",
  placedExercise: "Placed an exercise.",
  placedEvent: "Placed a race or an event.",
  proposedMain: "Proposed a main-race change.",
  locked: "Locked a session.",
  unlocked: "Restored rio's session.",
  noAthletes: "No athletes yet.",
  newCode: "A new code replaces the last one.",
  missingDay: "That day is not in this plan.",
  coachOnly: "Only a coach can do that.",
  tryAgain: "Something went wrong. Try again.",
  loading: "Loading",
  close: "Close",
  teamName: "Team",
} as const;

const ISO = /^(\d{4})-(\d{2})-(\d{2})$/;
const LOCKED = "coach_session_locked";

export type ExerciseWrite = {
  placed_on: string;
  exercise_id: string;
  athlete_id?: string;
};

export type EventWrite = {
  athlete_id: string;
  event_on: string;
  kind: "race" | "event";
  name: string;
  main: boolean;
};

export type LockWrite = {
  template_id: string;
};

export function calendarDay(value: string): boolean {
  const match = ISO.exec(value);
  if (!match) return false;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const date = new Date(Date.UTC(year, month - 1, day));
  return date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
}

function eventName(value: string): string | null {
  const text = value.trim();
  if (!text || text.length > 80) return null;
  for (const char of text) {
    const code = char.charCodeAt(0);
    if (code < 32 || code === 127) return null;
  }
  return text;
}

/** Null when the id is off the frozen menu, so the client does not post it. */
export function exerciseBody(
  day: string,
  exerciseId: string,
  menu: readonly string[],
  athleteId: string | null,
): ExerciseWrite | null {
  const id = exerciseId.trim();
  if (!calendarDay(day) || !id || !menu.includes(id)) return null;
  const body: ExerciseWrite = { placed_on: day, exercise_id: id };
  const athlete = athleteId?.trim() || "";
  if (athlete) body.athlete_id = athlete;
  return body;
}

/** Null when the kind, the name, or a main flag on an event is refused. */
export function eventBody(input: {
  athleteId: string;
  day: string;
  kind: string;
  name: string;
  main: boolean;
}): EventWrite | null {
  const athlete = input.athleteId.trim();
  if (!athlete || !calendarDay(input.day)) return null;
  if (input.kind !== "race" && input.kind !== "event") return null;
  if (input.main && input.kind !== "race") return null;
  const name = eventName(input.name);
  if (!name) return null;
  return {
    athlete_id: athlete,
    event_on: input.day,
    kind: input.kind,
    name,
    main: input.main === true,
  };
}

/** Null when the template is not on that day's allowed list. */
export function lockBody(templateId: string, allowed: readonly string[]): LockWrite | null {
  const id = templateId.trim();
  if (!id || !allowed.includes(id)) return null;
  return { template_id: id };
}

export function sessionLocked(reasonCodes: readonly string[] | undefined): boolean {
  return reasonCodes?.includes(LOCKED) === true;
}

export function workoutChoiceLabels(ids: readonly string[]): { id: string; label: string }[] {
  const labels = ids.map((id) => {
    const named = workoutLabel(id);
    return named === "Workout" ? id : named;
  });
  const counts = new Map<string, number>();
  for (const label of labels) counts.set(label, (counts.get(label) || 0) + 1);
  return ids.map((id, index) => {
    const label = labels[index] || id;
    const shown = (counts.get(label) || 0) > 1 ? `${label} (${id})` : label;
    return { id, label: shown };
  });
}

export function writeProblem(
  error: { status: number; reason: string; message: string },
  fallback: string,
): string {
  if (error.reason === "workout_not_allowed") return COPY.notAllowed;
  if (error.reason === "day_done") return COPY.dayDone;
  if (error.reason === "coach_template_refused") return COPY.notOnMenu;
  if (error.reason === "coach_date_required") return COPY.dateRequired;
  if (error.reason === "coach_event_name") return COPY.nameRequired;
  if (error.reason === "coach_event_kind") return COPY.kindRequired;
  if (error.reason === "coach_main_race_pending") return COPY.mainPending;
  if (error.status === 403) return error.message || COPY.coachOnly;
  return error.message || fallback;
}
