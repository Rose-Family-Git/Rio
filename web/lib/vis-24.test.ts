import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
const enhance = readFileSync(new URL("../app/enhance.css", import.meta.url), "utf8");

test("SV17 shared hover is one spring lift", () => {
  const hover = css.slice(css.indexOf("/* SV17."));
  const block = hover.slice(0, hover.indexOf(".rio-primary:active"));
  for (const selector of [
    ".rio-primary:hover",
    ".rio-secondary:hover",
    ".rio-phase:hover",
    "a.rio-cal-day:hover",
    "a.rio-card:hover",
    ".rio-lib-row:hover",
    ".rio-stretch-card:hover",
    ".rio-past-item:hover",
    ".rio-hit:hover .rio-mini",
    ".rio-hit:hover .rio-daycard",
  ]) {
    assert.equal(block.includes(selector), true, selector);
  }
  assert.match(block, /@media \(hover: hover\) and \(pointer: fine\)/);
  assert.match(block, /transform: translate3d\(0, calc\(-1 \* var\(--rio-rise-sm\)\), 0\)/);
  assert.equal(block.includes("translate:"), false);
  assert.equal(enhance.includes("translate: 0 -2px"), false);
  assert.equal(enhance.includes(".rio-phase:hover { outline"), false);
  assert.equal(
    enhance.includes(".rio-v3 :is(.rio-stretch-card, .rio-lib-row, .rio-past-item):hover { transform: none;"),
    false,
  );
  assert.match(enhance, /\.rio-v3 \.rio-phase:hover,\s*\.rio-v3 a\.rio-cal-day:hover \{[\s\S]*?var\(--rio-rise-sm\)/);
  assert.match(css, /prefers-reduced-motion: reduce\)[\s\S]*?\.rio-phase, a\.rio-cal-day[\s\S]*?transform: none !important/);
});

test("SV18 one focus ring is 2px accent, 3px out, and it does not stack", () => {
  assert.match(css, /button:focus-visible,[\s\S]*?\[role="button"\]:focus-visible \{[\s\S]*?outline: 2px solid var\(--accent\);[\s\S]*?outline-offset: 3px;/);
  assert.equal(css.includes("outline-offset: 1px"), false);
  assert.equal(css.includes("outline-offset: 2px"), false);
  assert.equal(enhance.includes("outline-offset: 1px"), false);
  assert.equal(enhance.includes("outline-offset: 2px"), false);
  assert.equal(css.includes("outline-color: var(--on-nav)"), false);
  assert.match(css, /:is\(\.rio-appearance, \.rio-segments\) label:has\(input:focus-visible\) \{[\s\S]*?outline: 2px solid var\(--accent\);/);
  assert.match(css, /:is\(\.rio-appearance, \.rio-segments\) input:focus-visible \{[\s\S]*?outline: none;/);
  assert.match(css, /> \.rio-disclosure > button:focus-visible \{[\s\S]*?outline: none;/);
  assert.match(css, /\.rio-auth-card input:focus-visible[\s\S]*?outline: 2px solid var\(--accent\);[\s\S]*?outline-offset: 3px;/);
  assert.match(css, /\.rio-region:focus-visible \{[\s\S]*?outline: 2px solid var\(--accent\);[\s\S]*?outline-offset: 3px;/);
  assert.equal(css.includes(".rio-region:focus-visible path"), false);
  assert.match(enhance, /\.rio-v3 #rio-week-heading:focus \{[\s\S]*?outline: 2px solid var\(--accent\);[\s\S]*?outline-offset: 3px;/);
  assert.equal(css.includes("input:focus { border-color: #c94a25;"), false);
  assert.equal(css.includes(".rio-auth-card input:focus { border-color: #c94a25; outline: none; }"), false);
});
