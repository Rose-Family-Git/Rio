import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import { fileURLToPath } from "node:url";
import {
  PAGE_MOTION_CEILING_MS,
  RARE_WIN_MARK,
  STAGGER_HOLD_MS,
  STAGGER_LIMIT,
  claimRareWin,
  instantResult,
  markOnResult,
  navShouldArm,
  pageMovesWithViewTransitions,
  pageNeedsFallback,
  keyframeProperties,
  pageShouldRise,
  shouldCelebrate,
  shouldPlayPageEnter,
  splashMotion,
  staggerDelayMs,
  staggerPlays,
  viewTransitionOverages,
} from "./motion.ts";

const appDir = path.join(path.dirname(fileURLToPath(import.meta.url)), "../app");

describe("nav underline", () => {
  it("grows when the page changes and stays put on the same page", () => {
    assert.equal(navShouldArm(null, "/home"), true);
    assert.equal(navShouldArm("/home", "/plan"), true);
    assert.equal(navShouldArm("/home", "/home"), false);
  });

  it("rises the first time a page is shown and not on the same page again", () => {
    assert.equal(pageShouldRise(null, "home"), true);
    assert.equal(pageShouldRise("plan", "home"), true);
    assert.equal(pageShouldRise("home", "home"), false);
  });
});

describe("page transitions", () => {
  const support = { css: true, api: true, reduce: false };

  it("plays an enter only after the first paint, when the path changes", () => {
    assert.equal(shouldPlayPageEnter(null, "/privacy"), false);
    assert.equal(shouldPlayPageEnter("/privacy", "/privacy"), false);
    assert.equal(shouldPlayPageEnter("/privacy", "/terms"), true);
  });

  it("uses the View Transitions API when the browser can name a class", () => {
    assert.equal(pageMovesWithViewTransitions(support), true);
    assert.equal(pageNeedsFallback(support), false);
    assert.equal(pageMovesWithViewTransitions({ ...support, css: false }), false);
    assert.equal(pageNeedsFallback({ ...support, css: false }), true);
    assert.equal(pageNeedsFallback({ ...support, api: false }), true);
  });

  it("skips the positional move when motion is reduced", () => {
    const reduce = { ...support, reduce: true };
    assert.equal(pageMovesWithViewTransitions(reduce), false);
    assert.equal(pageNeedsFallback(reduce), false);
  });

  it("keeps the page transition inside the 250ms ceiling", () => {
    const globals = fs.readFileSync(path.join(appDir, "globals.css"), "utf8");
    const enhance = fs.readFileSync(path.join(appDir, "enhance.css"), "utf8");
    assert.match(globals, /--rio-ease-spring:\s*cubic-bezier\(0\.34,\s*1\.56,\s*0\.64,\s*1\)/);
    assert.match(globals, /--rio-dur-page:\s*250ms/);
    assert.match(globals, /--rio-rise-sm:\s*4px/);
    assert.match(globals, /--rio-scale-pop:\s*0\.96/);
    assert.match(globals, /transform var\(--rio-dur-s\) var\(--rio-ease-spring\)/);
    assert.match(globals, /scale\(var\(--rio-scale-pop\)\)/);
    assert.match(globals, /var\(--rio-ease-press\)/);
    assert.match(enhance, /animation: rio-vt-in var\(--rio-dur-page\)/);
    assert.match(enhance, /animation: rio-vt-out var\(--rio-dur-xs\)/);
    assert.match(enhance, /view-transition-name: rio-nav/);
    assert.equal(PAGE_MOTION_CEILING_MS, 250);
    assert.deepEqual(viewTransitionOverages(enhance), []);
    assert.deepEqual(viewTransitionOverages("::view-transition-new(.rio-enter) { animation-duration: 320ms; }"), ["320ms"]);
  });

  it("moves a day card and a saved-rep ring inside the same ceiling", () => {
    const enhance = fs.readFileSync(path.join(appDir, "enhance.css"), "utf8");
    assert.match(enhance, /\.page-plan \.rio-daycard \{[^}]*animation: rio-daycard-in var\(--rio-dur-page\)/);
    assert.match(enhance, /label\.is-rep-saved::after \{[^}]*animation: rio-rep-ring var\(--rio-dur-page\)/);
    assert.match(enhance, /rio-slide-next var\(--rio-dur-page\)/);
    assert.match(enhance, /rio-slide-prev var\(--rio-dur-page\)/);
    assert.equal(enhance.includes("260ms"), false);
    assert.deepEqual(keyframeProperties(enhance, "rio-daycard-in").sort(), ["opacity", "transform"]);
    assert.deepEqual(keyframeProperties(enhance, "rio-rep-ring").sort(), ["opacity", "transform"]);
    assert.match(enhance, /animation: rio-focus-sheet var\(--rio-dur-page\)/);
    assert.match(enhance, /animation-name: rio-focus-card/);
    assert.deepEqual(keyframeProperties(enhance, "rio-focus-sheet").sort(), ["opacity", "transform"]);
    assert.deepEqual(keyframeProperties(enhance, "rio-focus-card").sort(), ["opacity", "transform"]);
    assert.deepEqual(keyframeProperties(enhance, "rio-focus-fade"), ["opacity"]);
    assert.deepEqual(keyframeProperties("/* missing */", "rio-daycard-in"), []);
    const sample = "@keyframes rio-rep-ring { from { opacity: 1; transform: scale(1); } to { opacity: 0; transform: scale(1.04); } }";
    const parsed = keyframeProperties(sample, "rio-rep-ring");
    assert.deepEqual(parsed.sort(), ["opacity", "transform"]);
  });
});

describe("first six stagger once", () => {
  it("rises the first six blocks and leaves the rest still", () => {
    for (let index = 0; index < STAGGER_LIMIT; index += 1) {
      assert.equal(staggerPlays(index), true);
      assert.equal(staggerDelayMs(index), index * 50);
    }
    assert.equal(staggerPlays(6), false);
    assert.equal(staggerDelayMs(6), null);
    assert.equal(staggerPlays(-1), false);
    assert.equal(STAGGER_HOLD_MS >= 50 * 5 + 320, true);
  });

  it("staggers only the first six, and the seventh does not rise", () => {
    const globals = fs.readFileSync(path.join(appDir, "globals.css"), "utf8");
    assert.match(globals, /\.rio-stagger > \*:nth-child\(2\) \{ animation-delay: var\(--rio-stagger\); \}/);
    assert.match(globals, /\.rio-stagger > \*:nth-child\(6\) \{ animation-delay: calc\(var\(--rio-stagger\) \* 5\); \}/);
    assert.match(globals, /\.rio-stagger > \*:nth-child\(n \+ 7\) \{[^}]*animation: none;/);
    assert.equal(globals.includes("nth-child(n + 6)"), false);
    assert.match(globals, /\.rio-lib-row\.is-in-stagger/);
    assert.match(globals, /\.rio-past-row\.is-in-stagger/);
  });
});

describe("rare win and instant numbers", () => {
  it("springs only a smashing result, and the number is already final", () => {
    assert.equal(shouldCelebrate(RARE_WIN_MARK, false), true);
    assert.equal(shouldCelebrate("on_track", false), false);
    assert.equal(shouldCelebrate("not_hitting", false), false);
    assert.equal(shouldCelebrate("smashing", true), false);
    assert.equal(shouldCelebrate(null, false), false);
    assert.equal(instantResult("70.4, 71.0"), "70.4, 71.0");
    assert.equal(markOnResult("70.4, 71.0 · smashing"), "smashing");
    assert.equal(markOnResult("74.0 · on_track"), "on_track");
    assert.equal(markOnResult("Completed · Ahead · 70"), null);
    assert.equal(markOnResult("70.4"), null);
  });

  it("plays the celebration once per result", () => {
    const first = claimRareWin(null, "2026-11-10:70.4 · smashing");
    assert.equal(first.play, true);
    const again = claimRareWin(first.next, "2026-11-10:70.4 · smashing");
    assert.equal(again.play, false);
    const other = claimRareWin(again.next, "2026-11-11:69.0 · smashing");
    assert.equal(other.play, true);
    assert.equal(claimRareWin(null, "").play, false);
  });

  it("keeps the spring and the burst on opacity and transform, with no count-up", () => {
    const enhance = fs.readFileSync(path.join(appDir, "enhance.css"), "utf8");
    const globals = fs.readFileSync(path.join(appDir, "globals.css"), "utf8");
    assert.match(enhance, /animation: rio-digit var\(--rio-doherty\)/);
    assert.match(enhance, /\.rio-result-num\.is-rare \.rio-result-figure \{[^}]*animation: rio-win-spring/);
    assert.equal(/\.rio-result[^{]*\{[^}]*rio-digit/.test(enhance), false);
    assert.equal(enhance.includes("clip-path"), false);
    assert.match(enhance, /@keyframes rio-win-spring \{[^}]*opacity:[^}]*transform:/);
    assert.match(enhance, /@keyframes rio-burst \{[^}]*opacity:[^}]*transform:/);
    assert.match(enhance, /@keyframes rio-mask \{[^}]*opacity:[^}]*transform:/);
    assert.match(globals, /@media \(prefers-reduced-motion: reduce\)[\s\S]*?\.rio-win-burst \{ display: none !important; \}/);
    assert.match(enhance, /@media \(prefers-reduced-motion: reduce\)[\s\S]*?\.rio-win-burst \{ display: none !important; \}/);
    for (const name of ["rio-win-spring", "rio-burst", "rio-mask", "rio-up", "rio-pop", "rio-tag"]) {
      const body = keyframeBody(enhance, name);
      const props = body.match(/[a-z-]+\s*(?=:)/g) || [];
      assert.ok(props.length > 0, name);
      for (const prop of props) {
        assert.ok(["opacity", "transform", "translate", "scale"].includes(prop), `${name} ${prop}`);
      }
    }
  });
});

function keyframeBody(css: string, name: string): string {
  const start = css.indexOf(`@keyframes ${name}`);
  assert.ok(start >= 0, name);
  const open = css.indexOf("{", start);
  let depth = 0;
  for (let index = open; index < css.length; index += 1) {
    if (css[index] === "{") depth += 1;
    if (css[index] === "}") {
      depth -= 1;
      if (depth === 0) return css.slice(open + 1, index);
    }
  }
  return "";
}

describe("splash S1-S5", () => {
  it("enters once per tab, stays quiet when motion is reduced, and a new tab enters", () => {
    assert.equal(splashMotion(false, false), "enter");
    assert.equal(splashMotion(true, false), "still");
    assert.equal(splashMotion(false, true), "quiet");
    assert.equal(splashMotion(true, true), "quiet");
  });
});
