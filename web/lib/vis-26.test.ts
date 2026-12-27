import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { AUTH_PHOTO } from "./auth-photo.ts";
import { SUPPORT_COPY, SUPPORT_EMAIL } from "./support-copy.ts";

test("support copy names the public mailbox and does not promise a reply", () => {
  assert.equal(SUPPORT_EMAIL, "riorunning.app@gmail.com");
  assert.match(SUPPORT_COPY, /Questions or feedback\? Email riorunning\.app@gmail\.com/);
  assert.match(SUPPORT_COPY, /There is no live chat, and a reply is not promised/);
  assert.equal(SUPPORT_COPY.includes("chasejrose5"), false);
  assert.equal(/\b(score|probability|readiness)\b/.test(SUPPORT_COPY), false);
});

test("the splash hero is in the HTML before the headline, and the headline does not wait", () => {
  const splash = readFileSync(new URL("../components/Splash.tsx", import.meta.url), "utf8");
  const track = readFileSync(new URL("../components/TrackPhoto.tsx", import.meta.url), "utf8");
  const enhance = readFileSync(new URL("../app/enhance.css", import.meta.url), "utf8");
  const photo = splash.indexOf("rio-splash-photo");
  const headline = splash.indexOf("<h1>");
  assert.ok(photo >= 0 && headline > photo);
  assert.match(track, /fetchPriority=\{priority \? "high" : "low"\}/);
  assert.match(splash, /TrackPhoto priority/);
  assert.match(splash, /<Footer /);
  assert.match(splash, /Your race,/);
  assert.equal(splash.includes("<SupportLine />"), false);
  assert.match(enhance, /\.rio-splash-copy \{[\s\S]*?animation:\s*none;/);
  assert.match(
    enhance,
    /\.rio-splash\.is-entering h1 \{ animation: none; \}/,
  );
  assert.equal(enhance.includes("clip-path: inset"), false);
  const fade = enhance.slice(enhance.indexOf(".rio-splash.is-entering .rio-reason-line"));
  assert.match(fade, /animation: rio-fade 200ms var\(--rio-ease-out\) both/);
});

test("auth screens preload the floodlight photo the way the splash preloads the track", () => {
  const auth = readFileSync(new URL("../components/AuthScreen.tsx", import.meta.url), "utf8");
  const backdrop = readFileSync(new URL("../components/AuthBackdrop.tsx", import.meta.url), "utf8");
  const username = readFileSync(new URL("../components/UsernameFinish.tsx", import.meta.url), "utf8");
  const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
  assert.match(auth, /<AuthBackdrop \/>/);
  assert.match(username, /<AuthBackdrop \/>/);
  assert.match(backdrop, /preload\(AUTH_PHOTO\.src/);
  assert.match(backdrop, /fetchPriority: "high"/);
  assert.match(backdrop, /fetchPriority="high"/);
  assert.match(backdrop, /className="rio-auth-photo"/);
  assert.equal(AUTH_PHOTO.src.endsWith("login.webp"), true);
  assert.equal(AUTH_PHOTO.src.includes("startup-track"), false);
  const screen = css.slice(css.indexOf(".auth-screen {"), css.indexOf(".rio-auth-card {"));
  assert.equal(screen.includes("login"), false);
  assert.match(screen, /background-image:\s*none/);
});
