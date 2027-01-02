/**
 * Loading map for Sign in. Steps 10–12.
 * Motion on this path is opacity and transform only.
 * A first load does not paint a preloader.
 */

/** The API sentence for a rejected email or password. */
export const WRONG_PASSWORD = "Email or password does not match.";

export const SIGNING_IN_LABEL = "Signing in";

export const OPENING_LABEL = "Opening your plan";

export const LOAD_TOO_LONG = "This page took too long to load.";

export function isWrongPassword(message: string): boolean {
  return message === WRONG_PASSWORD;
}

export type GateVisit = "first" | "returning";

export type GateStatus = "loading" | "in" | "out" | "unreachable";

/** What covers `/` while the session and the next page are chosen. */
export type GateCover = "splash" | "opening" | "retry" | "wake";

/**
 * Step 10 stays on the sign-in form (the red shake). It is not a cover.
 * Step 11: a signed-in wait, and a returning visit, show the opening line.
 * That wait is not the grey Home skeleton and not a blank hold.
 * Step 12: a first load with an unknown session is the splash. No preloader.
 * A first visit stays on the splash when the session host is unreachable, so
 * the hero is not swapped for the wake screen.
 * After Get started or Log in hides the homepage, a pending or unreachable
 * session check shows the wake screen with Retry. Never a blank hold.
 */
export function gateCover(
  status: GateStatus,
  visit: GateVisit,
  timedOut: boolean,
  continued = false,
): GateCover {
  if (continued && (status === "unreachable" || status === "loading")) return "wake";
  if (status === "unreachable") return visit === "first" ? "splash" : "wake";
  const waiting = status === "in" || (visit === "returning" && (status === "loading" || status === "out"));
  if (timedOut && waiting) return "retry";
  if (waiting) return "opening";
  return "splash";
}

/** The marketing page is the first paint. There is no preloader in front of it. */
export function firstLoadPreloader(): boolean {
  return false;
}

/** Runs before first paint so a returning visit does not flash the splash. */
export const VISIT_BOOT =
  `(function(){try{var seen=sessionStorage.getItem("rio_startup_seen")==="1";var skip=/(?:^|[?&])skip=1(?:&|$)/.test(location.search);if(seen||skip)document.documentElement.setAttribute("data-rio-visit","returning");}catch(e){}})();`;
