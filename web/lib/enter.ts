import { api, prefetchHome, termsRequired } from "./api.ts";
import { needsEasyPace, pathAfterSeason, rememberLanding } from "./landing.ts";
import type { Athlete } from "./types.ts";
import { offerWatchStep } from "./watch-step.ts";

export const MARK_INTRO_KEY = "rio_mark_intro";

export type AppPath = "/home" | "/start" | "/easy-pace" | "/intro" | "/watch";

export function markIntroLater(): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.setItem(MARK_INTRO_KEY, "1");
}

/** Home claims the flag once its prefetched payload is on screen. */
export function takeIntroMark(): boolean {
  if (typeof window === "undefined") return false;
  if (window.sessionStorage.getItem(MARK_INTRO_KEY) !== "1") return false;
  window.sessionStorage.removeItem(MARK_INTRO_KEY);
  return true;
}

/**
 * Where a signed-in runner goes, without a stop on `/`.
 * Home's GET is started here and reused by the Home screen.
 * The intro flag is saved after that read, so the write cannot drop it.
 */
let destinationInflight: Promise<AppPath> | null = null;

/** Start the reads sign-in needs so they overlap the session probe. */
export function warmDestinationReads(athlete?: { legal_accepted?: boolean } | null): void {
  if (athlete && athlete.legal_accepted === false) return;
  void api.heartRate().catch(() => undefined);
  void api.currentSeason().catch(() => undefined);
}

export function destinationAfterSignIn(athlete: Athlete): Promise<AppPath> {
  if (destinationInflight) return destinationInflight;
  destinationInflight = resolveDestination(athlete).finally(() => {
    destinationInflight = null;
  });
  return destinationInflight;
}

async function resolveDestination(athlete: Athlete): Promise<AppPath> {
  // Heart rate is a prompt on Home, not a gate. A missing reading does not
  // change where sign-in, Google, or the splash sends this runner.
  // The season read starts immediately so it overlaps the session probe.
  if (athlete.legal_accepted === false) return "/home";
  const seasonPromise = api.currentSeason();
  if (needsEasyPace(athlete)) {
    void seasonPromise.catch(() => undefined);
    if (await offerWatchStep(athlete.id)) return "/watch";
    return "/easy-pace";
  }
  const homeWarm = prefetchHome().catch(() => undefined);
  try {
    const season = await seasonPromise;
    const path = pathAfterSeason(athlete, season);
    if (path === "/easy-pace" || path === "/intro") return path;
    rememberLanding(path);
    if (season && athlete.prefs?.intro_seen !== true) {
      if (path === "/home") markIntroLater();
      else void api.patchSettings({ intro_seen: true }).catch(() => undefined);
    }
    // Keep the Home GET in flight. A slow wake must not hold the redirect.
    if (path === "/home") {
      await Promise.race([homeWarm, new Promise((resolve) => setTimeout(resolve, 2_000))]);
    }
    return path;
  } catch (caught) {
    if (termsRequired(caught)) return "/home";
    // A failed season read must not leave a signed-in runner on Log in.
    rememberLanding("/home");
    await homeWarm;
    return "/home";
  }
}
