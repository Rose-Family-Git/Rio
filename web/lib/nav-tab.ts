/** Phone and desktop parent tabs. Match the pathname only: drop the query and a trailing slash. */

export type BottomTab = "Home" | "Plan" | "Activity" | "Library" | "More";

const LIBRARY = new Set(["/library", "/stretch", "/recovery", "/core", "/foam", "/training"]);

const MORE = new Set([
  "/more",
  "/past-seasons",
  "/when-to-start",
  "/profile",
  "/settings",
  "/coach-signup",
  "/review",
  "/guide",
  "/about",
  "/creators",
  "/teams",
]);

const HOME = new Set(["/home", "/intro", "/start", "/heart-rate", "/easy-pace", "/watch"]);

const NONE = new Set(["/admin", "/last-session", "/ledger", "/decisions", "/goal", "/next", "/reviews", "/unsubscribe"]);

/** Pathname with the query, hash, and a trailing slash removed. */
export function navPath(raw: string | null | undefined): string {
  const text = String(raw || "");
  const cut = text.split("#")[0]?.split("?")[0] || "/";
  if (cut.length > 1 && cut.endsWith("/")) return cut.slice(0, -1) || "/";
  return cut || "/";
}

export function sameNavPath(path: string | null | undefined, href: string): boolean {
  return navPath(path) === navPath(href);
}

function under(path: string, root: string): boolean {
  return path === root || path.startsWith(`${root}/`);
}

/**
 * Parent bottom tab for a signed-in route.
 * `null` means mark no tab. Coach `/team` returns More so a phone can light that tab;
 * desktop still lets the page `active="Team"` win.
 */
export function parentTab(raw: string | null | undefined): BottomTab | null {
  const path = navPath(raw);
  if (LIBRARY.has(path)) return "Library";
  if (MORE.has(path) || under(path, "/teams") || under(path, "/team")) return "More";
  if (HOME.has(path)) return "Home";
  if (path === "/plan" || path === "/session") return "Plan";
  if (path === "/activity") return "Activity";
  if (NONE.has(path) || under(path, "/admin")) return null;
  return null;
}
