import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const activity = readFileSync(new URL("../components/ActivityView.tsx", import.meta.url), "utf8");
const last = readFileSync(new URL("../components/LastSessionView.tsx", import.meta.url), "utf8");
const library = readFileSync(new URL("../components/LibraryView.tsx", import.meta.url), "utf8");
const focus = readFileSync(new URL("../components/LibraryFocusCard.tsx", import.meta.url), "utf8");
const css = readFileSync(new URL("../components/vis-13.css", import.meta.url), "utf8");
const globals = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");

test("Activity keeps one primary per state and the existing sentences", () => {
  assert.match(activity, /<Link className="rio-primary" href="\/start">Generate season plan<\/Link>/);
  assert.match(activity, /mode === "error"[\s\S]*?<button type="button" className="rio-primary"/);
  assert.match(activity, /className="rio-text-link rio-activity-refresh"/);
  assert.equal(activity.includes("rio-primary rio-activity-refresh"), false);
  assert.match(activity, /<LogRun /);
  assert.match(activity, /<PaceSection \/>/);
  assert.match(activity, /namedSyncLine\(/);
  assert.match(activity, /INTERVALS_EMPTY/);
  assert.match(activity, /LOG_EMPTY/);
  assert.match(activity, /Runs could not be loaded\. Try Refresh in a moment\./);
  assert.equal(activity.includes("429"), false);
  assert.equal(/\b(score|probability|readiness)\b/.test(activity), false);
});

test("Library and Last session keep one primary and the existing copy", () => {
  assert.match(library, /className="rio-primary"/);
  assert.match(library, /Try again/);
  assert.match(library, /placeholder="Search workouts"/);
  assert.match(library, /The quality that workout builds, such as speed or endurance\./);
  assert.match(library, /No workouts\./);
  assert.match(focus, /className="rio-lib-focus-close"/);
  assert.match(focus, /aria-label="Previous workout"/);
  assert.match(focus, /aria-label="Next workout"/);
  assert.match(focus, /className="rio-secondary"/);
  assert.match(focus, /focusClipReady\(\)/);
  assert.equal(last.includes("rio-primary"), false);
  assert.match(last, /<h1>Last Session<\/h1>/);
  assert.match(last, />\s*Session\s*</);
  assert.equal(/\b(score|probability|readiness)\b/.test(library + focus + last), false);
});

test("the VIS-13 sheet uses the four type sizes, a 16px rhythm, and 44px targets", () => {
  for (const token of ["var(--fs-16)", "var(--fs-24)", "var(--fs-32)", "var(--fs-48)"]) {
    assert.match(css, new RegExp(token.replace(/[()]/g, "\\$&")));
  }
  assert.match(css, /min-height:\s*44px/);
  assert.match(css, /min-height:\s*48px/);
  assert.match(css, /margin-top:\s*16px/);
  assert.equal(css.includes("font-size: 13px"), false);
  assert.equal(/\.rio-mark-label\s*\{[^}]*color:/.test(css), false);
  assert.match(globals, /\.rio-run-attribution,\s*\.rio-daycard-attribution\s*\{[^}]*font-size:\s*13px/);
});
