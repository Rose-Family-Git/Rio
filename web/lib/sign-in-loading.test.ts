import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  LOAD_TOO_LONG,
  OPENING_LABEL,
  SIGNING_IN_LABEL,
  VISIT_BOOT,
  WRONG_PASSWORD,
  firstLoadPreloader,
  gateCover,
  isWrongPassword,
} from "./sign-in-loading.ts";

test("a wrong password is the mismatch sentence only", () => {
  assert.equal(WRONG_PASSWORD, "Email or password does not match.");
  assert.equal(isWrongPassword(WRONG_PASSWORD), true);
  assert.equal(isWrongPassword("Enter an email address."), false);
  assert.equal(isWrongPassword("Sign-in is not available right now. Try again later."), false);
  assert.equal(isWrongPassword(""), false);
});

test("the loading map never puts a preloader on the first paint", () => {
  assert.equal(firstLoadPreloader(), false);
  assert.equal(gateCover("loading", "first", false), "splash");
  assert.equal(gateCover("loading", "first", true), "splash");
  assert.equal(gateCover("out", "first", false), "splash");
  assert.equal(gateCover("out", "first", true), "splash");
});

test("after sign-in the wait is an opening line that can end", () => {
  assert.equal(gateCover("in", "first", false), "opening");
  assert.equal(gateCover("in", "returning", false), "opening");
  assert.equal(gateCover("in", "first", true), "retry");
  assert.equal(gateCover("in", "returning", true), "retry");
  assert.equal(gateCover("loading", "returning", false), "opening");
  assert.equal(gateCover("loading", "returning", true), "retry");
  assert.equal(gateCover("out", "returning", false), "opening");
  assert.equal(gateCover("unreachable", "first", false), "splash");
  assert.equal(gateCover("unreachable", "first", true), "splash");
  assert.equal(gateCover("unreachable", "returning", false), "wake");
  assert.equal(gateCover("unreachable", "first", false, true), "wake");
  assert.equal(gateCover("loading", "first", false, true), "wake");
  assert.equal(gateCover("loading", "first", false, false), "splash");
  assert.equal(gateCover("unreachable", "returning", false, false), "wake");
  assert.equal(OPENING_LABEL, "Opening your plan");
  assert.equal(SIGNING_IN_LABEL, "Signing in");
  assert.equal(LOAD_TOO_LONG, "This page took too long to load.");
});

test("the shake uses transform only, and the first load has no skeleton cover", () => {
  const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
  const start = css.indexOf("@keyframes rio-shake");
  const end = css.indexOf(".rio-auth-card.is-shake");
  assert.ok(start !== -1 && end > start);
  const frames = css.slice(start, end);
  assert.match(frames, /transform:/);
  assert.equal(/width|height|margin|padding|top:|left:|background/.test(frames), false);
  assert.match(css, /\.rio-auth-card\.is-mismatch[\s\S]*?border-color:\s*var\(--danger\)/);

  const gate = readFileSync(new URL("../components/Gate.tsx", import.meta.url), "utf8");
  assert.equal(gate.includes("PageSkeleton"), false);
  assert.match(gate, /gateCover/);
  assert.match(gate, /OPENING_LABEL/);
  assert.match(gate, /useLoadDeadline/);
  assert.match(gate, /rio-opening-screen/);

  const screen = readFileSync(new URL("../components/AuthScreen.tsx", import.meta.url), "utf8");
  assert.match(screen, /is-mismatch/);
  assert.match(screen, /is-shake/);
  assert.match(screen, /SIGNING_IN_LABEL/);
  assert.match(screen, /OPENING_LABEL/);
  const signIn = screen.slice(screen.indexOf("export function SignInScreen"), screen.indexOf("export function CreateAccountScreen"));
  assert.match(signIn, /isWrongPassword/);
  assert.match(signIn, /useLoadDeadline/);

  const layout = readFileSync(new URL("../app/layout.tsx", import.meta.url), "utf8");
  assert.match(layout, /VISIT_BOOT/);
  assert.match(VISIT_BOOT, /rio_startup_seen/);
  assert.match(VISIT_BOOT, /data-rio-visit/);
});
