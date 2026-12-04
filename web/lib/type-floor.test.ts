import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const sheets = ["globals.css", "enhance.css", "legal.css"].map((name) => ({
  name,
  css: readFileSync(new URL(`../app/${name}`, import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, ""),
}));

function lengthPx(raw: string): number | null {
  const value = raw.trim().toLowerCase();
  if (value.endsWith("px")) return Number.parseFloat(value);
  if (value.endsWith("rem") || value.endsWith("em")) return Number.parseFloat(value) * 16;
  return null;
}

test("type utilities sit on a 13px floor", () => {
  const css = sheets[0].css;
  assert.match(css, /--fs-floor:\s*13px/);
  assert.match(css, /--fs-xs:\s*var\(--fs-floor\)/);
  assert.match(css, /--fs-eyebrow:\s*13px/);
  assert.match(css, /--fs-eyebrow-phone:\s*16px/);
  for (const name of [".rio-type-floor", ".rio-type-sm", ".rio-type-body", ".rio-type-eyebrow"]) {
    assert.equal(css.includes(name), true, name);
  }
});

test("no authored text size is under 13px", () => {
  for (const { name, css } of sheets) {
    for (const match of css.matchAll(/font-size:\s*([^;}{]+)/g)) {
      const raw = match[1].trim();
      const clamp = raw.match(/^clamp\(\s*([^,]+)\s*,/i);
      const size = lengthPx(clamp ? clamp[1] : raw);
      if (size === null) continue;
      assert.ok(size >= 13, `${name} ${raw} computes to ${size}px`);
    }
  }
  const activity = readFileSync(new URL("../components/ActivityView.tsx", import.meta.url), "utf8");
  assert.equal(/fontSize="(?:[0-9]|1[0-2])"/.test(activity), false);
  assert.match(sheets[0].css, /\.rio-volume-line text[\s\S]*font-size:\s*var\(--fs-floor\)/);
});

test("uppercase is two rules: eyebrows, then the section index", () => {
  const css = sheets.map((sheet) => sheet.css).join("\n");
  const rules = [...css.matchAll(/([^{]+)\{[^}]*text-transform:\s*uppercase[^}]*\}/g)];
  assert.equal(rules.length, 2);
  assert.match(rules[0][1], /\.rio-eyebrow/);
  assert.match(rules[0][1], /\.rio-hello-plan/);
  assert.equal(rules[1][1].includes(".rio-index"), true);
  assert.equal(rules[1][1].includes(".rio-eyebrow"), false);
});

test("the phone hero eyebrow is 16px and white", () => {
  const css = sheets[1].css;
  assert.match(
    css,
    /@media \(max-width:\s*720px\)\s*\{[\s\S]*\.rio-v3 \.rio-hero :is\([^)]*\.rio-hello-plan[^)]*\)[\s\S]*font-size:\s*var\(--fs-eyebrow-phone\);[\s\S]*color:\s*#fff;/,
  );
});
