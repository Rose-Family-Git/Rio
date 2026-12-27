/** Visual-only checks stored in the browser. They do not change training or completion. */

export type CheckKind = "session" | "stretch" | "core" | "foam";

export function checkStorageKey(kind: CheckKind, date: string): string {
  return `rio-${kind}-checks:${date}`;
}

export function readChecks(kind: CheckKind, date: string): Record<string, boolean> {
  if (typeof window === "undefined" || !date) return {};
  try {
    const raw = window.localStorage.getItem(checkStorageKey(kind, date));
    if (!raw) return {};
    const parsed = JSON.parse(raw) as unknown;
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return {};
    const out: Record<string, boolean> = {};
    for (const [key, value] of Object.entries(parsed as Record<string, unknown>)) {
      if (value === true) out[key] = true;
    }
    return out;
  } catch {
    return {};
  }
}

export function writeChecks(kind: CheckKind, date: string, checks: Record<string, boolean>): void {
  if (typeof window === "undefined" || !date) return;
  const kept: Record<string, boolean> = {};
  for (const [key, value] of Object.entries(checks)) {
    if (value) kept[key] = true;
  }
  window.localStorage.setItem(checkStorageKey(kind, date), JSON.stringify(kept));
}
