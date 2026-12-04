/** Library labels. The menu itself stays on GET /library. */

export function countLabel(count: number): string {
  const noun = count === 1 ? "workout" : "workouts";
  return `${count} ${noun}`;
}

export function capacityClass(family: string): string {
  const token = family.toLowerCase().replace(/[^a-z0-9_]/g, "");
  return token ? `rio-lib-cap rio-cap rio-cap-${token}` : "rio-lib-cap rio-cap";
}

/** The purpose word the focus API already chose. */
export function focusPurposeWord(purpose: string | null | undefined): string {
  if (purpose === "build") return "Build";
  if (purpose === "recover") return "Recover";
  if (purpose === "sharpen") return "Sharpen";
  return "";
}
