import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
const enhance = readFileSync(new URL("../app/enhance.css", import.meta.url), "utf8");
const legal = readFileSync(new URL("../app/legal.css", import.meta.url), "utf8");
const reviews = readFileSync(new URL("../app/reviews/reviews.css", import.meta.url), "utf8");
const doc = readFileSync(new URL("../../docs/design/tokens.md", import.meta.url), "utf8");
const ci = readFileSync(new URL("../../.github/workflows/ci.yml", import.meta.url), "utf8");
const pkg = JSON.parse(readFileSync(new URL("../package.json", import.meta.url), "utf8")) as {
  scripts: Record<string, string>;
};

function block(source: string, header: RegExp): string {
  const found = header.exec(source);
  assert.ok(found, header.source);
  const open = source.indexOf("{", found.index);
  let depth = 0;
  for (let i = open; i < source.length; i += 1) {
    if (source[i] === "{") depth += 1;
    else if (source[i] === "}") {
      depth -= 1;
      if (depth === 0) return source.slice(open + 1, i);
    }
  }
  throw new Error(`unclosed ${header.source}`);
}

function vars(body: string): Record<string, string> {
  const out: Record<string, string> = {};
  const clean = body.replace(/\/\*[\s\S]*?\*\//g, "");
  for (const part of clean.split(";")) {
    const cut = part.indexOf(":");
    if (cut < 0) continue;
    const key = part.slice(0, cut).trim();
    const value = part.slice(cut + 1).trim();
    if (key.startsWith("--")) out[key] = value;
  }
  return out;
}

function lengthPx(raw: string): number {
  const value = raw.trim().toLowerCase();
  if (value.endsWith("px")) return Number.parseFloat(value);
  if (value.endsWith("rem") || value.endsWith("em")) return Number.parseFloat(value) * 16;
  throw new Error(`not a length: ${raw}`);
}

function clampEnd(value: string, which: "min" | "max"): number {
  const match = value.match(/^clamp\(\s*([^,]+)\s*,\s*[^,]+,\s*([^)]+)\)$/i);
  assert.ok(match, value);
  return lengthPx(which === "min" ? match[1] : match[2]);
}

function contract(): Record<string, string> {
  const fence = doc.match(/```tokens\n([\s\S]*?)```/);
  assert.ok(fence, "docs/design/tokens.md is missing the tokens fence");
  const out: Record<string, string> = {};
  for (const line of fence[1].split("\n")) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    const cut = trimmed.indexOf(":");
    assert.ok(cut > 0, trimmed);
    out[trimmed.slice(0, cut).trim()] = trimmed.slice(cut + 1).trim();
  }
  return out;
}

const light = vars(block(css, /:root\s*\{/));
const agreed = contract();

test("the token guard runs in CI", () => {
  assert.match(pkg.scripts["test:tokens"] ?? "", /token-guard\.test\.ts/);
  assert.match(pkg.scripts["test:unit"] ?? "", /lib\/\*\.test\.ts/);
  assert.match(ci, /npm run test:tokens/);
});

function channel(hex: string, shift: number): number {
  const value = parseInt(hex.slice(1), 16);
  const raw = ((value >> shift) & 255) / 255;
  return raw <= 0.04045 ? raw / 12.92 : ((raw + 0.055) / 1.055) ** 2.4;
}

function contrast(ink: string, background: string): number {
  const luminance = (hex: string) => 0.2126 * channel(hex, 16) + 0.7152 * channel(hex, 8) + 0.0722 * channel(hex, 0);
  const hi = Math.max(luminance(ink), luminance(background));
  const lo = Math.min(luminance(ink), luminance(background));
  return (hi + 0.05) / (lo + 0.05);
}

test("the token contract matches the light token table", () => {
  for (const [name, value] of Object.entries(agreed)) {
    assert.equal(light[name], value, name);
  }
  for (const name of ["color", "type", "space", "radius", "elevation", "pattern"]) {
    assert.match(css, new RegExp(`/\\* token table: ${name}`));
  }
});

test("race gold keeps ink at 8.20:1", () => {
  assert.equal(light["--race"], "#d9a21b");
  assert.equal(light["--on-race"], "#121110");
  assert.equal(contrast(light["--on-race"], light["--race"]).toFixed(2), "8.20");
  const dark = vars(block(css, /:root\[data-theme="dark"\]\s*\{/));
  assert.equal(dark["--race"], undefined);
  assert.equal(dark["--on-race"], undefined);
  assert.match(enhance, /\.rio-race-button\s*\{[^}]*background:\s*var\(--race\)/);
  assert.match(enhance, /\.rio-race-button\s*\{[^}]*color:\s*var\(--on-race\)/);
});

test("D3 grain stays on paper and the countdown number is oversized", () => {
  assert.match(light["--pattern"], /radial-gradient/);
  assert.match(light["--hatch"], /repeating-linear-gradient/);
  assert.match(css, /background-image:\s*var\(--pattern\)/);
  assert.match(enhance, /background-image:\s*var\(--pattern\)/);
  assert.match(legal, /background-image:\s*var\(--pattern\)/);
  assert.match(reviews, /background-image:\s*var\(--pattern\)/);
  assert.match(css, /\.rio-display-num\s*\{[^}]*font-size:\s*var\(--fs-num\)/);
  assert.match(enhance, /\.rio-v3\.page-home \.rio-display-num\s*\{[^}]*font-size:\s*var\(--fs-num\)/);

  const number = clampEnd(light["--fs-num"], "min");
  const hero = clampEnd(light["--fs-hero"], "min");
  const headlines = [...enhance.matchAll(/\.rio-v3\.page-home \.rio-display\s*\{[^}]*font-size:\s*clamp\(\s*([^,\s]+)/g)];
  assert.equal(headlines.length, 2);
  assert.ok(number > hero);
  for (const headline of headlines) {
    const floor = lengthPx(headline[1]);
    assert.ok(number > floor, `${number}px number is not above the ${floor}px headline`);
  }
  assert.ok(clampEnd(light["--fs-num"], "max") > 88);
});
