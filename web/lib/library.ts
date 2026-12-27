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

const CAPACITY_ORDER = [
  "Aerobic",
  "Anaerobic",
  "Aerobic power",
  "Max velocity",
  "Race readiness",
  "Speed endurance",
  "Speed",
  "Threshold",
];

function groupId(name: string): string {
  const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "group";
  return `lib-${slug}`;
}

/** One group per capacity, across the whole filtered list. */
export function libraryGroups<T>(rows: T[], nameOf: (row: T) => string): LibraryGroup<T>[] {
  const buckets = new Map<string, T[]>();
  const seen: string[] = [];
  for (const row of rows) {
    const name = nameOf(row).trim() || "—";
    const list = buckets.get(name);
    if (list) {
      list.push(row);
      continue;
    }
    buckets.set(name, [row]);
    seen.push(name);
  }
  const ordered = [
    ...CAPACITY_ORDER.filter((name) => buckets.has(name)),
    ...seen.filter((name) => !CAPACITY_ORDER.includes(name)),
  ];
  return ordered.map((name) => ({ id: groupId(name), name, rows: buckets.get(name) || [] }));
}

/** The purpose word the focus API already chose. */
export function focusPurposeWord(purpose: string | null | undefined): string {
  if (purpose === "build") return "Build";
  if (purpose === "recover") return "Recover";
  if (purpose === "sharpen") return "Sharpen";
  return "";
}
