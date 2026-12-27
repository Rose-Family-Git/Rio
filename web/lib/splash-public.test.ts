import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const splash = readFileSync(new URL("../components/Splash.tsx", import.meta.url), "utf8");
const photo = readFileSync(new URL("../components/TrackPhoto.tsx", import.meta.url), "utf8");
const css = readFileSync(new URL("../app/enhance.css", import.meta.url), "utf8");
const hero = readFileSync(new URL("../components/homepage-hero.css", import.meta.url), "utf8");
const globals = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
const legal = readFileSync(new URL("../app/legal.css", import.meta.url), "utf8");

const landing = css.slice(css.indexOf("/* Landing."), css.indexOf(".rio-old-home"));

test("the splash keeps the photo and the new hero copy, and drops the old eyebrow", () => {
  assert.match(splash, /Your race,/);
  assert.match(splash, /your plan/);
  assert.match(splash, /Your/);
  assert.match(splash, /result/);
  assert.match(splash, /<h1>/);
  assert.match(splash, /SplashContinue/);
  assert.match(splash, /PublicTopBar/);
  assert.match(splash, /Free while in beta/);
  assert.equal(splash.includes("Runner Intelligence Owned"), false);
  assert.equal(splash.includes("<SupportLine />"), false);
  assert.match(photo, /className=\{className\}/);
  assert.match(photo, /rio-splash-photo/);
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
  assert.match(hero, /\.rio-hero-go-pill\s*\{[^}]*height:\s*62px/);
  assert.match(hero, /\.rio-hero-body\s*\{[^}]*color:\s*rgba\(255,\s*255,\s*255,\s*0\.78\)/);
  assert.match(hero, /\.rio-hero h1/);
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
