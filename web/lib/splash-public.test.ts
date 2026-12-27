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
  assert.match(splash, /SplashContinue/);
  assert.match(splash, /Free while in beta/);
  assert.match(splash, /SignedOutNav/);
  assert.equal(splash.includes("<SupportLine />"), false);
  assert.match(splash, /className="rio-splash-photo"/);
  const nav = readFileSync(new URL("../components/SignedOutNav.tsx", import.meta.url), "utf8");
  assert.match(nav, /rio-splash-bar/);
  assert.equal(SPLASH_LINE, "An 800 app for everyone, built from your own times.");
  assert.equal(splash.includes("Every rep has a reason"), false);
  assert.equal(splash.includes("Understand the work behind your goal"), false);
  assert.equal(splash.includes("rio-brand-mark"), false);
  assert.equal(landing.includes("startup-track"), false);
  assert.match(landing, /\.rio-splash-photo/);
});

test("the public bar is 48px and the splash uses four type sizes on a 16px rhythm", () => {
  for (const token of ["--fs-16: 16px", "--fs-24: 24px", "--fs-32: 32px", "--fs-48: 48px"]) {
    assert.equal(globals.includes(token), true, token);
  }
  assert.match(landing, /\.rio-nav\.rio-nav-signed-out\s*\{[^}]*height:\s*48px/);
  assert.match(globals, /--nav-h:\s*64px/);
  assert.match(globals, /\.rio-nav\s*\{[^}]*min-height:\s*64px/);
  assert.match(legal, /\.rio-legal-top\s*\{[^}]*height:\s*48px/);
  assert.match(legal, /font-size:\s*var\(--fs-16\)/);
  assert.match(legal, /\.rio-legal-top a[\s\S]*?min-height:\s*44px/);
  assert.match(globals, /\.rio-signed-out-login\s*\{[^}]*min-height:\s*44px/);
  assert.match(landing, /\.rio-splash-strip \.rio-legal-links a\s*\{[^}]*min-height:\s*44px/);

  assert.match(landing, /\.rio-splash \.rio-brand-owned\s*\{[^}]*font-size:\s*16px/);
  assert.match(landing, /\.rio-splash h1\s*\{[^}]*font-size:\s*var\(--fs-32\)/);
  assert.match(landing, /\.rio-splash h1\s*\{[^}]*font-size:\s*var\(--fs-48\)/);
  assert.match(landing, /\.rio-splash-copy \.rio-splash-support\s*\{[^}]*font-size:\s*var\(--fs-24\)/);
  assert.match(landing, /\.rio-nav\.rio-nav-signed-out \.rio-brand[\s\S]*?font-size:\s*var\(--fs-16\)/);
  assert.match(landing, /\.rio-splash-copy\s*\{[^}]*gap:\s*16px/);
  assert.match(landing, /\.rio-splash-strip\s*\{[^}]*gap:\s*16px/);
  assert.match(landing, /\.rio-splash-strip\s*\{[^}]*padding:\s*16px/);
  assert.match(landing, /@media \(min-width: 1024px\)\s*\{[\s\S]*?\.rio-splash-actions\s*\{[\s\S]*?position:\s*absolute/);
});

test("the splash entrance fades opacity for 200ms and the headline does not wait", () => {
  assert.match(globals, /--rio-dur-fade:\s*200ms/);
  assert.match(globals, /@keyframes rio-splash-fade\s*\{[^}]*from\s*\{\s*opacity:\s*0;\s*\}[^}]*to\s*\{\s*opacity:\s*1;\s*\}/);
  assert.match(css, /animation:\s*rio-splash-fade\s+var\(--rio-dur-fade\)\s+linear\s+both/);
  assert.match(css, /\.rio-splash-copy\s*\{[^}]*animation:\s*none/);
  assert.match(css, /\.rio-splash\.is-entering h1\s*\{\s*animation:\s*none;\s*\}/);
  assert.match(css, /animation: rio-fade 200ms var\(--rio-ease-out\) both/);
  assert.equal(landing.includes("clip-path"), false);
  assert.equal(css.includes("clip-path: inset"), false);
  assert.match(css, /@keyframes rio-mask/);
});
