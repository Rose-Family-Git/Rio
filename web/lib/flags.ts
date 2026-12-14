/** Public feature flags. Values are not secrets.

`NEXT_PUBLIC_RIO_TEAMS_ENABLED` gates coach-mode screens. Unset, false, or
anything other than `true` / `1` keeps every `/teams` path and `/team` as a
404 and hides the Team link. The server allowlist is `RIO_FEATURE_TEAMS_USERS` on the
API, not this variable.
*/

export function teamsEnabled(value?: string | null): boolean {
  const raw = value === undefined ? process.env.NEXT_PUBLIC_RIO_TEAMS_ENABLED : value;
  const text = (raw ?? "").trim().toLowerCase();
  return text === "1" || text === "true";
}

/**
 * REVIEWS_ENABLED. Unset means on. 0, false, or off turn it off.
 * Lawyer notes are not read. They gate nothing.
 */
export function reviewsEnabled(raw: string | undefined = process.env.REVIEWS_ENABLED): boolean {
  if (typeof raw !== "string") return true;
  const text = raw.trim().toLowerCase();
  if (!text) return true;
  return text !== "0" && text !== "false" && text !== "off";
}

/**
 * REVIEWS_HOLD_MEDICAL. Unset means off. 1, true, or on turn it on.
 * Lawyer notes are not read. They gate nothing.
 */
export function reviewsHoldMedical(raw?: string | null): boolean {
  const value = raw === undefined ? process.env.REVIEWS_HOLD_MEDICAL : raw;
  if (typeof value !== "string") return false;
  const text = value.trim().toLowerCase();
  return text === "1" || text === "true" || text === "on";
}
