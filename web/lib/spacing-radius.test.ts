import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const sheets = ["globals.css", "enhance.css", "legal.css"].map((name) => ({
  name,
  css: readFileSync(new URL(`../app/${name}`, import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, ""),
}));

const RADIUS = new Map([
  ["--radius-sm", 10],
  ["--radius", 12],
  ["--radius-card", 16],
  ["--radius-pill", 999],
  ["--radius-input", 10],
]);

const SPACING = /(?<![\w-])((?:scroll-)?(?:margin|padding)(?:-(?:top|right|bottom|left|block(?:-start|-end)?|inline(?:-start|-end)?))?)\s*:\s*([^;{}]+)/g;
const CORNER = /(?<![\w-])(border(?:-[a-z]+)*-radius)\s*:\s*([^;{}]+)/g;

function parts(value: string): string[] {
  return value
    .replace(/\s*!important\s*$/, "")
    .trim()
    .split("/")
    .flatMap((side) => side.trim().split(/\s+/))
    .filter(Boolean);
}

function radiusLength(token: string): number | null {
  if (token === "0" || token === "0px") return null;
  const ref = token.match(/^var\((--[\w-]+)\)$/);
  if (ref) {
    assert.equal(RADIUS.has(ref[1]), true, token);
    return RADIUS.get(ref[1]) ?? null;
  }
  const px = token.match(/^(\d+(?:\.\d+)?)px$/);
  assert.ok(px, token);
  return Number(px[1]);
}

test("the radius table is four values", () => {
  const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
  const start = css.indexOf("/* token table: radius");
  const end = css.indexOf("/* token table: elevation");
  assert.ok(start >= 0 && end > start);
  const defs = [...css.slice(start, end).matchAll(/(--radius[\w-]*)\s*:\s*([^;]+);/g)];
  assert.deepEqual(
    defs.map((match) => [match[1], match[2].trim()]),
    [
      ["--radius-sm", "10px"],
      ["--radius", "12px"],
      ["--radius-card", "16px"],
      ["--radius-pill", "999px"],
      ["--radius-input", "var(--radius-sm)"],
    ],
  );
});

test("corners use only the four radius values", () => {
  const found = new Set<number>();
  for (const sheet of sheets) {
    for (const match of sheet.css.matchAll(CORNER)) {
      for (const token of parts(match[2])) {
        const length = radiusLength(token);
        if (length !== null) found.add(length);
      }
    }
  }
  assert.deepEqual([...found].sort((a, b) => a - b), [10, 12, 16, 999]);
});

test("margins and padding have no rem literals", () => {
  const hits: string[] = [];
  for (const sheet of sheets) {
    for (const match of sheet.css.matchAll(SPACING)) {
      if (/rem/i.test(match[2])) hits.push(`${sheet.name} ${match[1]}: ${match[2].trim()}`);
    }
  }
  assert.deepEqual(hits, []);
});
