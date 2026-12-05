import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import { fileURLToPath } from "node:url";
import {
  PAGE_MOTION_CEILING_MS,
  navShouldArm,
  pageMovesWithViewTransitions,
  pageNeedsFallback,
  keyframeProperties,
  pageShouldRise,
  shouldPlayPageEnter,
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
