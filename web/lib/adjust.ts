// Copy for Too hard, move, skip, and undo. The source pages are not in the repo.

export const ADJUST_COPY = {
  tooHard: "Too hard",
  move: "Move",
  skip: "Skip",
  undo: "Undo",
  missedTitle: "Missed session",
  eased: "The next session of this kind is one step easier.",
  stays: "That session stays as written.",
  moved: "This hard day moved within the week.",
  moveStays: "This session stays on its day.",
  skipped: "Skipped. No mark was saved.",
  missed: "This session was missed. It does not set a mark.",
  undoOnly: "Undo is only available the same day.",
  undoHint: "You can undo this today.",
  restored: "The plan is back to how it was.",
  failed: "That change could not be saved.",
} as const;

const MOVE_STAYS = new Set([
  "missed_once",
  "missed_bound",
  "adapt_locked_day",
  "adapt_race_day",
  "smaller_race",
  "skip_bound",
]);

export function adjustLine(reason: string | undefined): string {
  if (reason === "eased_one_step") return ADJUST_COPY.eased;
  if (reason === "ease_bound") return ADJUST_COPY.stays;
  if (reason === "missed_moved") return ADJUST_COPY.moved;
  if (reason === "session_skipped") return ADJUST_COPY.skipped;
  if (reason === "undo_restored") return ADJUST_COPY.restored;
  if (reason === "undo_refused") return ADJUST_COPY.undoOnly;
  if (reason && MOVE_STAYS.has(reason)) return ADJUST_COPY.moveStays;
  return "";
}

export function missedCardLine(
  actual: { missed?: boolean; skipped?: boolean } | null | undefined,
  reasonCodes: string[] | undefined,
): string {
  if (actual?.skipped === true) return ADJUST_COPY.skipped;
  if (reasonCodes?.includes("missed_moved")) return ADJUST_COPY.moved;
  if (actual?.missed === true) return ADJUST_COPY.missed;
  return "";
}
