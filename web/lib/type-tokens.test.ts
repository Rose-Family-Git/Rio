import assert from "node:assert/strict";
import { readFileSync, statSync } from "node:fs";
import test from "node:test";

const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
const layout = readFileSync(new URL("../app/layout.tsx", import.meta.url), "utf8");
const legal = readFileSync(new URL("../app/legal.css", import.meta.url), "utf8");
const legalDoc = readFileSync(new URL("../components/LegalDocument.tsx", import.meta.url), "utf8");

const MANROPE = [
  "/fonts/manrope-latin-400-normal.woff2",
  "/fonts/manrope-latin-500-normal.woff2",
  "/fonts/manrope-latin-600-normal.woff2",
  "/fonts/manrope-latin-700-normal.woff2",
  "/fonts/manrope-latin-800-normal.woff2",
];

test("the web app loads one webfont family", () => {
  assert.equal(css.includes("Inter"), false);
  assert.equal(css.includes("inter-latin"), false);
  assert.equal(legal.includes("Inter"), false);
  assert.match(css, /--font:\s*Manrope,/);
  assert.match(css, /--display:\s*var\(--font\)/);

  const files: string[] = [];
  for (const body of css.matchAll(/@font-face\s*\{([^}]+)\}/g)) {
    const family = body[1].match(/font-family:\s*([^;]+);/)?.[1].trim();
    const url = body[1].match(/url\("([^"]+)"\)/)?.[1];
    if (url) {
      assert.equal(family, "Manrope");
      files.push(url);
    } else {
      assert.equal(family, '"Manrope Fallback"');
      assert.match(body[1], /local\(/);
    }
  }
  assert.deepEqual(files, MANROPE);

  for (const url of MANROPE) {
    const name = url.slice(url.lastIndexOf("/") + 1);
    for (const root of ["../../ui/static/fonts/", "../../ui/assets/fonts/"]) {
      const file = new URL(root + name, import.meta.url);
      const size = statSync(file).size;
      assert.ok(size > 0 && size < 40_000, `${name} ${size}`);
    }
  }
});

test("the document preloads two Manrope cuts", () => {
  const tags = layout.match(/<link rel="preload" href="\/fonts\/[^"]+" as="font"/g) || [];
  assert.deepEqual(tags, [
    '<link rel="preload" href="/fonts/manrope-latin-400-normal.woff2" as="font"',
    '<link rel="preload" href="/fonts/manrope-latin-800-normal.woff2" as="font"',
  ]);
  assert.equal(layout.includes("inter-latin"), false);
  assert.equal(legalDoc.includes("rel=\"preload\""), false);
});

test("globals.css keeps the token tables, including P6 and P7 motion", () => {
  for (const name of ["color", "type", "space", "radius", "elevation", "motion p6", "motion p7", "color, dark"]) {
    assert.match(css, new RegExp(`/\\* token table: ${name}`));
  }
  for (const token of [
    "--fw-regular: 400",
    "--fw-medium: 500",
    "--fw-semibold: 600",
    "--fw-bold: 700",
    "--fw-extrabold: 800",
    "--rio-ease-out:",
    "--rio-ease-move:",
    "--rio-ease-in:",
    "--rio-ease-press:",
    "--rio-ease-spring:",
    "--rio-dur-xs: 120ms",
    "--rio-dur-s: 180ms",
    "--rio-dur-m: 280ms",
    "--rio-dur-l: 420ms",
    "--rio-dur-xl: 600ms",
    "--rio-dur-page: 250ms",
    "--rio-stagger: 50ms",
    "--rio-rise-sm: 4px",
    "--rio-rise: 8px",
    "--rio-rise-lg: 12px",
    "--rio-slide: 24px",
    "--rio-digit-rise: 0.6em",
    "--rio-scale-pop: 0.96",
    "--rio-scale-from: 0",
    "--rio-scale-to: 1",
  ]) {
    assert.equal(css.includes(token), true, token);
  }
});
