/** Whether sign-up stops on /watch, and the connect handoff from a tile. */

import { API_TIMEOUT_MS, api, apiBase } from "./api.ts";
import { CONNECT_FAIL, connectedFlag, connectTarget, detailOf, intervalsMessage } from "./intervals-status.ts";
import { WATCH_BRANDS } from "./watch-brands.ts";

export const WATCH_SEEN_PREFIX = "rio_watch_seen:";
export const WATCH_CALLBACK_PATH = "/intervals/callback";
export const EASY_PACE_HREF = "/easy-pace";
export const NO_WATCH_HREF = "/settings#toc-logging";
export const SIGN_IN_HREF = "/sign-in?skip=1";

const OFFLINE = "The server could not be reached.";

export type WatchGate = "missing" | "sign-in" | "easy" | "show";

export type WatchStore = {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
};

/** Phone chrome at 375px wide. The full table fits a 667px-tall phone, including both actions. */
export const WATCH_FOLD = {
  width: 375,
  topNav: 52,
  bottomBar: 56,
  padTop: 8,
  title: 32,
  titleGap: 8,
  tile: 44,
  gap: 8,
  columns: 2,
  actions: 44,
} as const;

type StoreLike = WatchStore | null;

function browserStore(): StoreLike {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

export function seenKey(athleteId: string): string {
  return WATCH_SEEN_PREFIX + athleteId;
}

export function watchSeen(athleteId: string, store: StoreLike = browserStore()): boolean {
  if (!athleteId || !store) return false;
  try {
    return store.getItem(seenKey(athleteId)) === "1";
  } catch {
    return false;
  }
}

/** The only write this step makes. A blocked store must not trap the runner here. */
export function writeWatchSeen(athleteId: string, store: StoreLike = browserStore()): void {
  if (!athleteId || !store) return;
  try {
    store.setItem(seenKey(athleteId), "1");
  } catch {
    return;
  }
}

export function watchRows(count = WATCH_BRANDS.length, columns = WATCH_FOLD.columns): number {
  if (count < 1 || columns < 1) return 0;
  return Math.ceil(count / columns);
}

export function watchContentHeight(): number {
  const fold = WATCH_FOLD;
  const rows = watchRows();
  const tileBlock = rows * fold.tile + Math.max(0, rows - 1) * fold.gap;
  return fold.padTop + fold.title + fold.titleGap + tileBlock + fold.gap + fold.actions;
}

/** True when the tiles and both actions sit in the first screen. */
export function watchFitsFold(viewport: { width: number; height: number }): boolean {
  if (viewport.width < WATCH_FOLD.width || viewport.height < 1) return false;
  const chrome = viewport.width <= 720 ? WATCH_FOLD.topNav + WATCH_FOLD.bottomBar : WATCH_FOLD.topNav;
  return chrome + watchContentHeight() <= viewport.height;
}

/** The authorize URL's redirect path. Anything else is not the callback page. */
export function callbackPath(authorizeUrl: string): string {
  try {
    const redirect = new URL(authorizeUrl).searchParams.get("redirect_uri") ?? "";
    if (!redirect) return "";
    const path = new URL(redirect).pathname.replace(/\/+$/, "");
    return path || "/";
  } catch {
    return "";
  }
}

/** A known sentence. A token, a score, or any other detail is not shown. */
export function plainConnectError(status: number, detail: string): string {
  if (status === 0) return OFFLINE;
  return intervalsMessage(detail, CONNECT_FAIL);
}

async function send(path: string): Promise<{ status: number; body: unknown }> {
  let response: Response;
  try {
    response = await fetch(`${apiBase()}${path}`, {
      method: "GET",
      credentials: "include",
      cache: "no-store",
      signal: AbortSignal.timeout(API_TIMEOUT_MS),
    });
  } catch {
    return { status: 0, body: null };
  }
  const text = await response.text();
  if (!text) return { status: response.status, body: null };
  try {
    return { status: response.status, body: JSON.parse(text) as unknown };
  } catch {
    return { status: response.status, body: null };
  }
}

/** GET /intervals/connect. The returned URL is the only thing the browser follows. */
export async function beginWatchConnect(): Promise<{ href: string } | { message: string }> {
  const result = await send("/intervals/connect");
  const href = connectTarget(result.body);
  if (result.status === 200 && href && callbackPath(href) === WATCH_CALLBACK_PATH) return { href };
  return { message: plainConnectError(result.status, detailOf(result.body)) };
}

/**
 * Closed guard is missing (the page calls notFound).
 * A dead read, a connected source, or a seen flag is easy pace.
 * 401, or a signed-out visit while the guard is open, is sign-in.
 */
export async function loadWatchGate(athleteId: string, signedIn: boolean, store: StoreLike = browserStore()): Promise<WatchGate> {
  const result = await send("/intervals/status");
  if (result.status === 404) return "missing";
  if (result.status === 0 || (result.status !== 200 && result.status !== 401)) return "easy";
  if (result.status === 401 || !signedIn) return "sign-in";
  if (!athleteId || connectedFlag(result.body) || watchSeen(athleteId, store)) return "easy";
  try {
    const strava = await api.stravaStatus();
    if (strava.connected === true) return "easy";
  } catch {
    return "easy";
  }
  return "show";
}

/** Sign-in offers /watch only when this runner still needs an easy pace and the gate is open. */
export async function offerWatchStep(athleteId: string): Promise<boolean> {
  try {
    return (await loadWatchGate(athleteId, true)) === "show";
  } catch {
    return false;
  }
}
