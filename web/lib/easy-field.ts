import { PACE_ERROR } from "./profile.ts";
import { usualLongError } from "./usual-long.ts";

/** The easy-pace control an existing sentence belongs under. Empty means the form banner. */
export type EasyFieldName = "pace" | "usual";

export function easyPaceField(message: string): EasyFieldName | "" {
  if (message === PACE_ERROR) return "pace";
  if (message === usualLongError("miles") || message === usualLongError("km")) return "usual";
  return "";
}
