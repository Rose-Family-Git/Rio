import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { diagramLabelUnits, diagramRoom } from "./body-diagram.ts";

const enhance = readFileSync(new URL("../app/enhance.css", import.meta.url), "utf8");
const plan = readFileSync(new URL("../components/PlanView.tsx", import.meta.url), "utf8");

test("SV11 headings keep a 16px gap", () => {
  assert.match(enhance, /\.rio-v3 :is\(\.rio-hero, \.rio-plan-hero\) > :is\(h1, \.rio-display\) \{ margin-bottom: 16px; \}/);
  assert.match(enhance, /\.rio-v3 :is\(\.rio-hero, \.rio-plan-hero\) > \.rio-range \{ margin-top: 0; \}/);
  assert.match(enhance, /\.rio-v3 \.rio-section,[\s\S]*?margin-top: 16px; margin-bottom: 16px;/);
  assert.match(enhance, /\.page-about \.rio-index-light \{ margin-bottom: 16px; \}/);
});

test("SV12 the Plan label says Weeks and sits flush", () => {
  assert.match(plan, /className="rio-weeks-label">Weeks</);
  assert.match(enhance, /\.rio-v3\.page-plan \.rio-weeks > summary \{[\s\S]*?padding-left: 0;[\s\S]*?font-size: 16px;[\s\S]*?font-weight: 700;/);
});

test("SV13 About keeps 16px under the title and 24px before the first section", () => {
  assert.match(enhance, /\.page-about \.rio-photo-credit \{[\s\S]*?margin: 16px var\(--gutter\) 16px;/);
  assert.match(enhance, /\.page-about \.rio-card,[\s\S]*?\.page-about\.is-compact \.rio-card \{ padding: 24px 0; \}/);
});

test("SV14 week chips are equal bars", () => {
  assert.match(enhance, /\.rio-v3 \.rio-week-strip \{[\s\S]*?flex-wrap: nowrap;[\s\S]*?align-items: stretch;/);
  assert.match(enhance, /\.rio-v3 \.rio-week-chip \{[\s\S]*?flex: 1 1 0;[\s\S]*?min-height: 64px;[\s\S]*?overflow: hidden;/);
  assert.match(enhance, /\.rio-v3 \.rio-week-chip::after \{[\s\S]*?height: 4px;/);
});

test("SV15 the stretch diagram stays in the column and labels fit the gutter", () => {
  assert.match(enhance, /\.rio-v3 \.rio-bodies \{[\s\S]*?width: 100%;[\s\S]*?grid-template-columns: 1fr;/);
  assert.match(enhance, /@media \(min-width: 1100px\) \{[\s\S]*?\.rio-v3 \.rio-bodies \{ grid-template-columns: 1fr 1fr; \}/);
  const front = "-280 80 1400 1300";
  const room = diagramRoom(front, 708, "right");
  const wide = diagramLabelUnits(20, 1400, 1000, diagramRoom(front, 36, "left"), room);
  const narrow = diagramLabelUnits(20, 1400, 400, diagramRoom(front, 36, "left"), room);
  const cap = (room / (17 * 0.62)) * 0.92;
  assert.ok(wide <= (20 * 1400) / 1000 + 0.01);
  assert.ok(narrow <= cap + 0.01);
  assert.ok(narrow < (20 * 1400) / 400);
});

test("SV16 a collapsed settings card has no leftover bottom padding", () => {
  assert.match(enhance, /\.rio-v3\.page-settings \.rio-expander \{ padding: 0 24px 0; \}/);
  assert.match(enhance, /\.rio-v3\.page-settings \.rio-expander\[open\] \{ padding-bottom: 24px; \}/);
  assert.match(enhance, /\.rio-phase-details:not\(\[open\]\) > summary \{ padding-bottom: 0; \}/);
});
