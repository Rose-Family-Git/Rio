import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const library = readFileSync(new URL("../components/LibraryView.tsx", import.meta.url), "utf8");
const focus = readFileSync(new URL("../components/LibraryFocusCard.tsx", import.meta.url), "utf8");
const poster = readFileSync(new URL("../components/PosterPlay.tsx", import.meta.url), "utf8");
const stretch = readFileSync(new URL("../components/StretchLink.tsx", import.meta.url), "utf8");
const home = readFileSync(new URL("../components/HomeView.tsx", import.meta.url), "utf8");
const session = readFileSync(new URL("../components/SessionView.tsx", import.meta.url), "utf8");
const css = readFileSync(new URL("../components/ux-02a.css", import.meta.url), "utf8");
const loading = readFileSync(new URL("../app/library/loading.tsx", import.meta.url), "utf8");

test("UX-02a library paginates, keeps Mobility separate, and drops the placeholder clip", () => {
  assert.match(library, /LIBRARY_PAGE/);
  assert.match(library, /Show more/);
  assert.match(library, /libraryGroups/);
  assert.match(library, /Mobility & recovery/);
  assert.match(library, /href: "\/stretch"/);
  assert.match(library, /href: "\/recovery"/);
  assert.match(library, /href: "\/core"/);
  assert.match(library, /href: "\/foam"/);
  assert.match(library, /\.library\(\{ q: debounced, family: chosenFamily, phase: chosenPhase \}\)/);
  assert.match(focus, /rio-lib-focus-close/);
  assert.match(focus, /rio-lib-focus-footer/);
  assert.match(focus, /focusClipReady\(\)/);
  assert.match(poster, /focusClipReady\(\)/);
  assert.equal(focus.includes("rio-primary"), false);
  assert.match(css, /width:\s*44px/);
  assert.match(css, /height:\s*44px/);
  assert.match(css, /scrollbar-width:\s*none/);
  assert.match(loading, /PageSkeleton/);
});

test("UX-02a home and session show today's stretch and recovery", () => {
  assert.match(home, /<StretchLink today=\{home\.today\} \/>/);
  assert.match(session, /<StretchLink today=\{session\.date\} \/>/);
  assert.match(stretch, /Today&apos;s stretches/);
  assert.match(stretch, /Today&apos;s recovery/);
  assert.match(stretch, /href="\/recovery"/);
});
