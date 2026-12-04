/** The underline grows once, when the page actually changes. */
export function navShouldArm(previous: string | null, path: string): boolean {
  return previous !== path;
}

/** The page rise plays the first time a page is shown in this tab. */
export function pageShouldRise(previous: string | null, page: string): boolean {
  return previous !== page;
}

/** P9 ceiling. A page transition finishes inside this many milliseconds. */
export const PAGE_MOTION_CEILING_MS = 250;

export type PageMotionSupport = {
  css: boolean;
  api: boolean;
  reduce: boolean;
};

/** The page enter plays after the first paint in this tab, when the path changes. */
export function shouldPlayPageEnter(previous: string | null, path: string): boolean {
  return previous !== null && previous !== path;
}

/**
 * Chromium, Safari, and Firefox that understand view-transition-class
 * run the View Transitions API. Reduced motion skips the positional move.
 */
export function pageMovesWithViewTransitions(support: PageMotionSupport): boolean {
  return support.css && support.api && !support.reduce;
}

/** Same opacity and translate enter, for a browser that cannot run a view transition. */
export function pageNeedsFallback(support: PageMotionSupport): boolean {
  return !support.reduce && !pageMovesWithViewTransitions(support);
}

export function readPageMotionSupport(): PageMotionSupport {
  const css = typeof CSS !== "undefined" && CSS.supports("view-transition-class", "none");
  const api = typeof document !== "undefined" && typeof document.startViewTransition === "function";
  const reduce =
    typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  return { css, api, reduce };
}

/** The first six blocks rise. Anything after that is already there. */
export const STAGGER_LIMIT = 6;

/** Matches --rio-stagger. */
export const STAGGER_STEP_MS = 50;

/** Long enough for the sixth block to finish its rise, then the class can come off. */
export const STAGGER_HOLD_MS = STAGGER_STEP_MS * (STAGGER_LIMIT - 1) + 320;

/** A rare win is the rules mark for a result that beat the window. */
export const RARE_WIN_MARK = "smashing";

const RESULT_MARKS = new Set(["on_track", "not_hitting", RARE_WIN_MARK]);

/** True for one of the first six indexes. */
export function staggerPlays(index: number): boolean {
  return Number.isInteger(index) && index >= 0 && index < STAGGER_LIMIT;
}

/** Delay for a block that rises. Null when that block does not stagger. */
export function staggerDelayMs(index: number, step = STAGGER_STEP_MS): number | null {
  if (!staggerPlays(index)) return null;
  return index * step;
}

/** The rules mark on a session summary, when the line ends with one. */
export function markOnResult(summary: string): string | null {
  const parts = summary.split("·");
  if (parts.length < 2) return null;
  const mark = parts[parts.length - 1]?.trim() ?? "";
  return RESULT_MARKS.has(mark) ? mark : null;
}

/** The shown number is the final number. Nothing counts up to it. */
export function instantResult(text: string): string {
  return text;
}

/** Spring and burst for a rare win only, and only when motion is allowed. */
export function shouldCelebrate(mark: string | null | undefined, reduce: boolean): boolean {
  return mark === RARE_WIN_MARK && !reduce;
}

/** Play that celebration once per result in this tab. */
export function claimRareWin(seen: string | null, id: string): { play: boolean; next: string } {
  const nextSeen = seen || "";
  if (!id) return { play: false, next: nextSeen };
  const ids = nextSeen.split("\n").filter(Boolean);
  if (ids.includes(id)) return { play: false, next: nextSeen };
  return { play: true, next: [...ids, id].slice(-24).join("\n") };
}

export type SplashMotion = "enter" | "quiet" | "still";

/**
 * Splash S1–S5. Reduced motion is quiet. The same tab does not replay.
 * A new tab has not seen it, so it enters.
 */
export function splashMotion(seen: boolean, reduce: boolean): SplashMotion {
  if (reduce) return "quiet";
  if (seen) return "still";
  return "enter";
}

/** Property names inside one @keyframes block. P9 motion uses opacity and transform. */
export function keyframeProperties(css: string, name: string): string[] {
  const start = css.search(new RegExp(`@keyframes\\s+${name}\\s*\\{`));
  if (start < 0) return [];
  const open = css.indexOf("{", start);
  let depth = 0;
  let end = open;
  for (let i = open; i < css.length; i += 1) {
    if (css[i] === "{") depth += 1;
    else if (css[i] === "}") {
      depth -= 1;
      if (depth === 0) {
        end = i;
        break;
      }
    }
  }
  const body = css.slice(open + 1, end);
  const props = new Set<string>();
  for (const decl of body.matchAll(/(?:^|[{;\s])([a-z-]+)\s*:/g)) props.add(decl[1]);
  return [...props];
}

/** A raw millisecond in a view-transition rule that is past the ceiling. */
export function viewTransitionOverages(css: string, ceiling = PAGE_MOTION_CEILING_MS): string[] {
  const blocks = css.match(/::view-transition[^{]*\{[^}]*\}/g) || [];
  const over: string[] = [];
  for (const block of blocks) {
    for (const value of block.match(/\d+(?:\.\d+)?ms/g) || []) {
      const ms = Number(value.slice(0, -2));
      if (ms > ceiling) over.push(value);
    }
  }
  return over;
}
