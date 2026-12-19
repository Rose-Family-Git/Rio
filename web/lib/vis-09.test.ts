import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const vis = readFileSync(new URL("../app/vis-09.css", import.meta.url), "utf8");
const layout = readFileSync(new URL("../app/layout.tsx", import.meta.url), "utf8");
const legal = readFileSync(new URL("../app/legal.css", import.meta.url), "utf8");
const reviews = readFileSync(new URL("../app/reviews/reviews.css", import.meta.url), "utf8");
const review = readFileSync(new URL("../app/review/review.css", import.meta.url), "utf8");
const tool = readFileSync(new URL("../app/tools/800/tools.css", import.meta.url), "utf8");
const brands = readFileSync(new URL("./watch-brands.ts", import.meta.url), "utf8");

function frames(name: string): string {
  const start = vis.indexOf(`@keyframes ${name}`);
  assert.ok(start >= 0, name);
  const open = vis.indexOf("{", start);
  let depth = 0;
  for (let index = open; index < vis.length; index += 1) {
    if (vis[index] === "{") depth += 1;
    if (vis[index] === "}") {
      depth -= 1;
      if (depth === 0) return vis.slice(open + 1, index);
    }
  }
  return "";
}

test("text entrances stay opaque and button color snaps", () => {
  for (const name of [
    "rio-rise",
    "rio-page",
    "rio-daycard-in",
    "rio-slide-next",
    "rio-slide-prev",
    "rio-vt-in",
    "rio-vt-out",
    "rio-focus-sheet",
    "rio-focus-card",
  ]) {
    assert.equal(frames(name).includes("opacity: 0"), false, name);
    assert.match(frames(name), /opacity:\s*1/, name);
  }
  assert.equal(vis.includes("opacity: 0"), false);
  assert.match(vis, /button,\s*a,\s*input,[\s\S]*?transition-property:\s*transform/);
  assert.match(vis, /@media \(prefers-reduced-motion:\s*reduce\)[\s\S]*?transition-property:\s*none !important/);
  assert.match(vis, /::view-transition-new\(\*\)\s*\{[^}]*opacity:\s*1 !important/);
  const order = layout.indexOf('import "./vis-07.css"');
  assert.ok(order >= 0 && layout.indexOf('import "./vis-09.css"') > order);
  assert.equal(/\b(score|probability|readiness)\b/.test(vis + legal + reviews + review + tool), false);
});

test("privacy, reviews, and the 800 table use the four sizes on a 16px rhythm", () => {
  for (const sheet of [legal, reviews, tool]) {
    assert.match(sheet, /font-size:\s*var\(--fs-32\)/);
    assert.match(sheet, /font-size:\s*var\(--fs-48\)/);
    assert.match(sheet, /font-size:\s*var\(--fs-16\)/);
    assert.match(sheet, /min-height:\s*44px/);
    assert.equal(sheet.includes("clamp("), false);
  }
  assert.match(legal, /\.page-legal h2\s*\{[^}]*font-size:\s*var\(--fs-24\)/);
  assert.match(reviews, /\.rio-review-chip\s*\{[^}]*font-size:\s*var\(--fs-16\)/);
  const arrive = review.slice(review.indexOf("@keyframes rio-review-arrive"));
  assert.match(arrive, /opacity:\s*1/);
  assert.equal(arrive.includes("opacity: 0"), false);
  assert.match(tool, /\.rio-tool-top\s*\{[^}]*height:\s*48px/);
  assert.match(brands, /Use Intervals Companion first\./);
});
