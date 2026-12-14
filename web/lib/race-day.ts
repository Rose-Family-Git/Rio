import type { RaceSplits } from "./types.ts";

/** The goal 800. A race day is this template, or a card that already carries `race`. */
export const RACE_TEMPLATE_ID = "rr_800_r0_x1";

export type RaceButtonTone = "race" | "workout";

export type RaceButton = {
  label: "Today's Race!" | "Today's workout" | "Next workout";
  tone: RaceButtonTone;
};

export function isRaceTemplate(templateId: string | null | undefined): boolean {
  return (templateId || "").trim() === RACE_TEMPLATE_ID;
}

/** Gold only when the session on screen is today's race. Any other day stays orange. */
export function raceDayButton(
  todayIsSession: boolean,
  templateId: string | null | undefined,
  race?: unknown,
): RaceButton {
  if (todayIsSession && (isRaceTemplate(templateId) || race != null)) {
    return { label: "Today's Race!", tone: "race" };
  }
  if (todayIsSession) return { label: "Today's workout", tone: "workout" };
  return { label: "Next workout", tone: "workout" };
}

export type RaceMark = { label: string; clock: string };

export type RaceSplitTable = {
  caption: string;
  marks: RaceMark[];
  call: string;
};

function marksFor(row: RaceSplits): RaceMark[] {
  const clocks = row.clocks ?? [];
  return clocks.map((clock, index) => ({
    label: index === clocks.length - 1 ? "Finish" : String(row.split_meters?.[index] ?? ""),
    clock,
  }));
}

/** One table when the goal and today's 800 match. Both, labeled, when they do not. */
export function raceSplitTables(goal?: RaceSplits | null, today?: RaceSplits | null): RaceSplitTable[] {
  if (!goal && !today) return [];
  if (goal && today && today.line !== goal.line) {
    const todayCall = today.call && today.call !== goal.call ? today.call : "";
    return [
      { caption: "Goal", marks: marksFor(goal), call: goal.call || "" },
      { caption: "Today's 800", marks: marksFor(today), call: todayCall },
    ];
  }
  const row = goal ?? today;
  if (!row) return [];
  return [{ caption: "Splits", marks: marksFor(row), call: row.call || "" }];
}
