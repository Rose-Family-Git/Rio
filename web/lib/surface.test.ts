import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const globals = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
const enhance = readFileSync(new URL("../app/enhance.css", import.meta.url), "utf8");
const legal = readFileSync(new URL("../app/legal.css", import.meta.url), "utf8");

function channel(value: number): number {
  const s = value / 255;
  return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
}

function luminance(hex: string): number {
  const raw = hex.replace("#", "");
  const r = channel(parseInt(raw.slice(0, 2), 16));
  const g = channel(parseInt(raw.slice(2, 4), 16));
  const b = channel(parseInt(raw.slice(4, 6), 16));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function ratio(fg: string, bg: string): number {
  const a = luminance(fg);
  const b = luminance(bg);
  const [hi, lo] = a > b ? [a, b] : [b, a];
  return (hi + 0.05) / (lo + 0.05);
}

function block(css: string, header: RegExp): string {
  const found = header.exec(css);
  assert.ok(found, header.source);
  const open = css.indexOf("{", found.index);
  let depth = 0;
  for (let i = open; i < css.length; i += 1) {
    if (css[i] === "{") depth += 1;
    else if (css[i] === "}") {
      depth -= 1;
      if (depth === 0) return css.slice(open + 1, i);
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

function drops(css: string): string[] {
  return css.split("\n").flatMap((line, index) => {
    if (!/box-shadow\s*:/.test(line)) return [];
    if (/box-shadow\s*:\s*none\b/.test(line)) return [];
    if (/box-shadow\s*:\s*inset\b/.test(line)) return [];
    return [`${index + 1}: ${line.trim()}`];
  });
}

const light = vars(block(globals, /:root\s*\{/));
const dark = { ...light, ...vars(block(globals, /:root\[data-theme="dark"\]\s*\{/)) };
const signedIn = { ...light, ...vars(block(enhance, /\.rio-v3\s*\{/)) };

const pairs: Array<[string, string, string, number]> = [
  ["ink on paper", "--ink", "--paper", 4.5],
  ["ink-2 on paper", "--ink-2", "--paper", 4.5],
  ["ink-3 on paper", "--ink-3", "--paper", 4.5],
  ["ink on surface", "--ink", "--surface", 4.5],
  ["ink-2 on surface", "--ink-2", "--surface", 4.5],
  ["ink-3 on surface", "--ink-3", "--surface", 4.5],
  ["ink on raised", "--ink", "--raised", 4.5],
  ["ink-2 on raised", "--ink-2", "--raised", 4.5],
  ["accent text on paper", "--accent-text", "--paper", 4.5],
  ["accent text on surface", "--accent-text", "--surface", 4.5],
  ["success on paper", "--success", "--paper", 4.5],
  ["danger on paper", "--danger", "--paper", 4.5],
  ["accent on paper", "--accent", "--paper", 3],
  ["white on button", "#ffffff", "--button", 4.5],
  ["line-input on raised", "--line-input", "--raised", 3],
  ["on-nav on nav", "--on-nav", "--nav", 4.5],
  ["easy on surface", "--type-easy", "--surface", 3],
  ["speed on surface", "--type-speed", "--surface", 3],
  ["long on surface", "--type-long", "--surface", 3],
];

function misses(name: string, theme: Record<string, string>): string[] {
  const found: string[] = [];
  for (const [label, fg, bg, need] of pairs) {
    const fore = fg.startsWith("#") ? fg : theme[fg];
    const back = theme[bg];
    assert.equal(typeof fore, "string", `${name} ${fg}`);
    assert.equal(typeof back, "string", `${name} ${bg}`);
    const score = ratio(fore, back);
    if (score < need) found.push(`${name} ${label} ${score.toFixed(2)} < ${need}`);
  }
  return found;
}

test("cards have no drop shadow", () => {
  for (const token of ["--shadow-card", "--shadow-1", "--shadow-2"]) {
    assert.equal(light[token], "none", token);
    assert.equal(dark[token], "none", `dark ${token}`);
  }
  assert.deepEqual(drops(globals), []);
  assert.deepEqual(drops(enhance), []);
  assert.deepEqual(drops(legal), []);
});

test("cards use the hairline border", () => {
  assert.equal(light["--hairline"], "1px solid var(--line)");
  assert.match(globals, /\.rio-soft-card[\s\S]*?border:\s*var\(--hairline\)/);
  assert.match(globals, /\.rio-auth-card\s*\{[^}]*border:\s*var\(--hairline\)/);
  assert.match(enhance, /\.rio-v3 \.rio-card[\s\S]*?border:\s*var\(--hairline\)/);
});

test("paper carries a grain and quiet days keep the hatch", () => {
  assert.match(globals, /\/\* token table: pattern/);
  assert.match(light["--pattern"], /radial-gradient/);
  assert.match(dark["--pattern"], /radial-gradient/);
  assert.match(light["--hatch"], /repeating-linear-gradient/);
  assert.match(dark["--hatch"], /repeating-linear-gradient/);
  assert.match(globals, /background-image:\s*var\(--pattern\)/);
  assert.match(legal, /background-image:\s*var\(--pattern\)/);
});

test("prose is left aligned", () => {
  const centers = globals.split("\n").flatMap((line, index) => (
    /text-align:\s*center/.test(line) ? [`${index + 1}: ${line.trim()}`] : []
  ));
  assert.equal(centers.length, 2, centers.join("\n"));
  assert.match(globals, /\.rio-text-link\s*\{[^}]*text-align:\s*center/);
  assert.match(globals, /\.rio-intro li span\s*\{[^}]*text-align:\s*center/);
  assert.equal(enhance.includes("text-align: center"), false);
  assert.match(globals, /html, body \{[^}]*text-align:\s*left/);
  assert.match(enhance, /\.rio-v3 \.rio-empty\s*\{[^}]*text-align:\s*left/);
  assert.match(enhance, /\.auth-screen \.rio-auth-about\s*\{[^}]*text-align:\s*left/);
  assert.match(enhance, /\.rio-splash-strip\s*\{[^}]*text-align:\s*left/);
});

test("stylesheet color tokens meet WCAG AA", () => {
  assert.deepEqual(
    [
      ...misses("light", light),
      ...misses("dark", dark),
      ...misses("signed-in", signedIn),
    ],
    [],
  );
});
