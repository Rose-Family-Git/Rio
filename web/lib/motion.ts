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
