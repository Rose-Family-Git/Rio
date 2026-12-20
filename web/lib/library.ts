/** Library labels. The menu itself stays on GET /library. */

export function countLabel(count: number): string {
  const noun = count === 1 ? "workout" : "workouts";
  return `${count} ${noun}`;
}

/** First paint shows one page. Show more adds the next page. */
export const LIBRARY_PAGE = 20;

export function libraryPage<T>(rows: T[], shown: number): T[] {
  const limit = Number.isFinite(shown) ? Math.max(0, Math.floor(shown)) : 0;
  return rows.slice(0, limit);
}

export function capacityClass(family: string): string {
  const token = family.toLowerCase().replace(/[^a-z0-9_]/g, "");
  return token ? `rio-lib-cap rio-cap rio-cap-${token}` : "rio-lib-cap rio-cap";
}

export type LibraryGroup<T> = { id: string; name: string; rows: T[] };

/** Consecutive rows that share a capacity become one collapsible group. */
export function libraryGroups<T>(rows: T[], nameOf: (row: T) => string): LibraryGroup<T>[] {
  const groups: LibraryGroup<T>[] = [];
  const used = new Map<string, number>();
  for (const row of rows) {
    const name = nameOf(row).trim() || "—";
    const last = groups[groups.length - 1];
    if (last && last.name === name) {
      last.rows.push(row);
      continue;
    }
    const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "group";
    const base = `lib-${slug}`;
    const count = (used.get(base) ?? 0) + 1;
    used.set(base, count);
    groups.push({ id: count === 1 ? base : `${base}-${count}`, name, rows: [row] });
  }
  return groups;
}

/** The purpose word the focus API already chose. */
export function focusPurposeWord(purpose: string | null | undefined): string {
  if (purpose === "build") return "Build";
  if (purpose === "recover") return "Recover";
  if (purpose === "sharpen") return "Sharpen";
  return "";
}
