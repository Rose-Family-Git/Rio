/** Public feature flags. Values are not secrets.

`NEXT_PUBLIC_RIO_TEAMS_ENABLED` gates coach-mode screens. Unset, false, or
anything other than `true` / `1` keeps every `/teams` path as a 404 and
hides Team UI. The server allowlist is `RIO_FEATURE_TEAMS_USERS` on the
API, not this variable.
*/

export function teamsEnabled(value?: string | null): boolean {
  const raw = value === undefined ? process.env.NEXT_PUBLIC_RIO_TEAMS_ENABLED : value;
  const text = (raw ?? "").trim().toLowerCase();
  return text === "1" || text === "true";
}
