import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { HEART_RATE_COPY } from "./heart-rate.ts";
import { oneTimeFormat } from "./past.ts";

test("SV5 and SV6 one time format and one heart-rate sentence", () => {
  assert.equal(oneTimeFormat("1:58.00"), "1:58.0");
  assert.equal(oneTimeFormat("2:05.0"), "2:05.0");
  assert.match(HEART_RATE_COPY, /five Karvonen zones/);
  assert.equal(HEART_RATE_COPY.split(". ").length, 2);
});

test("SV7-SV10 the active tab, Library name, pills, jumps, and Creators phone eyebrow stay in the CSS", () => {
  const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
  const enhance = readFileSync(new URL("../app/enhance.css", import.meta.url), "utf8");
  const nav = readFileSync(new URL("../components/Nav.tsx", import.meta.url), "utf8");
  const library = readFileSync(new URL("../components/LibraryView.tsx", import.meta.url), "utf8");

  assert.match(enhance, /box-shadow: inset 0 -2px 0 var\(--accent\)/);
  assert.match(enhance, /\.rio-nav-indicator\.is-set/);
  assert.equal(nav.includes('label: "Training"'), false);
  assert.match(nav, /label: "Library"/);
  assert.match(nav, /aria-label="Library"/);
  assert.match(enhance, /@media \(max-width: 720px\)[\s\S]*?\.rio-subnav a \{[\s\S]*?border-radius: var\(--radius-pill\)/);
  assert.match(library, /aria-label="Workout groups"/);
  assert.match(library, /className="rio-lib-fold"/);
  assert.match(css, /@media \(max-width: 720px\) \{[\s\S]*?\.page-creators \.rio-hero \.rio-synthetic \{[\s\S]*?font-size: 16px;[\s\S]*?color: #fff;/);
});
