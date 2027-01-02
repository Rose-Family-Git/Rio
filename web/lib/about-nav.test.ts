import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { aboutAppNav, aboutAuthUnknown, aboutHostedSession, aboutSignupPrompts, ABOUT_SESSION_COOKIE } from "./about-nav.ts";

const page = readFileSync(new URL("../app/about/page.tsx", import.meta.url), "utf8");
const view = readFileSync(new URL("../components/AboutView.tsx", import.meta.url), "utf8");
const nav = readFileSync(new URL("../components/Nav.tsx", import.meta.url), "utf8");

test("a hosted session id is rio1. and between 9 and 199 characters", () => {
  assert.equal(ABOUT_SESSION_COOKIE, "rio_hosted");
  assert.equal(aboutHostedSession("rio1.playwrightaboutsession"), true);
  assert.equal(aboutHostedSession(`rio1.${"a".repeat(190)}`), true);
  assert.equal(aboutHostedSession("rio1."), false);
  assert.equal(aboutHostedSession("rio1.abcd"), true);
  assert.equal(aboutHostedSession("rio1.abc"), false);
  assert.equal(aboutHostedSession(`rio1.${"a".repeat(195)}`), false);
  assert.equal(aboutHostedSession("RIO1.playwrightaboutsession"), false);
  assert.equal(aboutHostedSession(""), false);
  assert.equal(aboutHostedSession(undefined), false);
  assert.equal(aboutHostedSession(null), false);
  assert.equal(aboutHostedSession("session"), false);
});

test("the app nav holds for a hosted cookie until the session read says out", () => {
  assert.equal(aboutAppNav(true, "loading"), true);
  assert.equal(aboutAppNav(true, "unreachable"), true);
  assert.equal(aboutAppNav(true, "in"), true);
  assert.equal(aboutAppNav(true, "out"), false);
  assert.equal(aboutAppNav(false, "loading"), false);
  assert.equal(aboutAppNav(false, "unreachable"), false);
  assert.equal(aboutAppNav(false, "in"), true);
  assert.equal(aboutAppNav(false, "out"), false);
});

test("sign-up prompts stay on a signed-out About and stay off once a session is known", () => {
  assert.equal(aboutAuthUnknown(false, "loading"), true);
  assert.equal(aboutAuthUnknown(false, "unreachable"), true);
  assert.equal(aboutAuthUnknown(false, "out"), false);
  assert.equal(aboutAuthUnknown(true, "loading"), false);
  assert.equal(aboutSignupPrompts(false, "loading", false), false);
  assert.equal(aboutSignupPrompts(false, "out", false), true);
  assert.equal(aboutSignupPrompts(false, "in", true), false);
  assert.equal(aboutSignupPrompts(true, "loading", false), false);
  assert.equal(aboutSignupPrompts(true, "unreachable", false), false);
  assert.equal(aboutSignupPrompts(true, "in", true), false);
  assert.equal(aboutSignupPrompts(true, "out", false), true);
  assert.equal(aboutSignupPrompts(false, "out", true), false);
});

test("About reads the session cookie on the server and the nav can hold the app bar", () => {
  assert.equal(page.includes("use client"), false);
  assert.match(page, /instant = false/);
  assert.match(page, /await connection\(\)/);
  assert.match(page, /await cookies\(\)/);
  assert.match(page, /aboutHostedSession/);
  assert.match(page, /ABOUT_SESSION_COOKIE/);
  assert.match(page, /<AboutView signedIn=\{signedIn\} \/>/);
  assert.match(view, /aboutSignupPrompts\(signedIn, status, athlete != null\)/);
  assert.match(view, /<Nav signedIn=\{signedIn\} \/>/);
  assert.match(view, /href="\/create-account"/);
  assert.match(view, /Create account/);
  assert.match(view, /href="\/sign-in"/);
  assert.match(view, />\s*Log in\s*</);
  assert.match(nav, /signedIn = false/);
  assert.match(nav, /signedIn && status !== "out"/);
  assert.equal(/\bscore\b|\bprobability\b|\breadiness\b/.test(page + view + nav), false);
});
