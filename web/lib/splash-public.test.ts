import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { SPLASH_LINE } from "./product-message.ts";

const splash = readFileSync(new URL("../components/Splash.tsx", import.meta.url), "utf8");
const css = readFileSync(new URL("../app/enhance.css", import.meta.url), "utf8");
const globals = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
const legal = readFileSync(new URL("../app/legal.css", import.meta.url), "utf8");

const landing = css.slice(css.indexOf("/* Landing."), css.indexOf(".rio-old-home"));

test("the splash keeps the photo and the eyebrow, drops the tagline, and uses the N49 line", () => {
  assert.match(splash, /Runner Intelligence Owned/);
  assert.match(splash, /<h1>/);
  assert.match(splash, /SPLASH_LINE/);
  assert.equal(SPLASH_LINE, "An 800 app for everyone, built from your own times.");
  assert.equal(splash.includes("Every rep has a reason"), false);
  assert.equal(splash.includes("Understand the work behind your goal"), false);
  assert.match(landing, /startup-track-1200\.webp/);
  assert.match(landing, /startup-track\.jpg/);
});

test("the public bar is 48px and the splash uses four type sizes on a 16px rhythm", () => {
  for (const token of ["--fs-16: 16px", "--fs-24: 24px", "--fs-32: 32px", "--fs-48: 48px"]) {
    assert.equal(globals.includes(token), true, token);
  }
  assert.match(landing, /\.rio-nav\.rio-nav-signed-out\s*\{[^}]*height:\s*48px/);
  assert.match(legal, /\.rio-legal-top\s*\{[^}]*height:\s*48px/);
  assert.match(legal, /font-size:\s*var\(--fs-16\)/);

  const sizes = [...landing.matchAll(/font-size:\s*([^;]+);/g)].map((match) => match[1].trim());
  assert.deepEqual([...new Set(sizes)].sort(), [
    "var(--fs-16)",
    "var(--fs-24)",
    "var(--fs-32)",
    "var(--fs-48)",
  ]);

  for (const prop of landing.matchAll(/(?:^|\s)(?:padding|margin|gap|height):\s*([^;]+);/g)) {
    for (const px of prop[1].matchAll(/(\d+)px/g)) {
      assert.equal(Number(px[1]) % 16, 0, prop[0]);
    }
  }
});

test("the splash entrance fades opacity for 200ms", () => {
  assert.match(globals, /--rio-dur-fade:\s*200ms/);
  assert.match(globals, /@keyframes rio-splash-fade\s*\{[^}]*from\s*\{\s*opacity:\s*0;\s*\}[^}]*to\s*\{\s*opacity:\s*1;\s*\}/);
  assert.match(css, /animation:\s*rio-splash-fade\s+var\(--rio-dur-fade\)\s+linear\s+both/);
  assert.equal(landing.includes("clip-path"), false);
  assert.equal(css.includes("rio-mask"), false);
  assert.equal(css.includes("letter-spacing: 0.3em"), false);
});
