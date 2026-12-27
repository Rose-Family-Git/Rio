import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { authField } from "./auth-field.ts";
import { UNCONFIRMED } from "./auth-copy.ts";
import { LOAD_TOO_LONG, WRONG_PASSWORD } from "./sign-in-loading.ts";

const auth = readFileSync(new URL("../components/AuthScreen.tsx", import.meta.url), "utf8");
const gate = readFileSync(new URL("../components/Gate.tsx", import.meta.url), "utf8");
const splash = readFileSync(new URL("../components/SplashContinue.tsx", import.meta.url), "utf8");
const css = readFileSync(new URL("../app/enhance.css", import.meta.url), "utf8");

function slice(source: string, start: string, end: string): string {
  const from = source.indexOf(start);
  const to = end ? source.indexOf(end, from + start.length) : source.length;
  assert.ok(from !== -1 && to !== -1, start);
  return source.slice(from, to);
}

function primaries(source: string): number {
  return source.match(/rio-primary/g)?.length ?? 0;
}

test("known sentences land under one field, and other sentences stay on the banner", () => {
  assert.equal(authField("Enter a name."), "name");
  assert.equal(authField("Enter an email address."), "email");
  assert.equal(authField("An account with that email already exists."), "email");
  assert.equal(authField(UNCONFIRMED), "email");
  assert.equal(authField("Use at least 8 characters."), "password");
  assert.equal(authField(WRONG_PASSWORD), "password");
  assert.equal(authField("Use 1 to 40 letters and digits, and include a letter."), "username");
  assert.equal(authField("That username is not available."), "username");
  assert.equal(authField("A username could not be saved."), "username");
  assert.equal(authField("You can change your username again on 2026-12-01."), "username");
  assert.equal(authField("You can change your username again in 30 days."), "username");
  assert.equal(authField("Too many attempts. Wait a few minutes and try again."), "");
  assert.equal(authField("Something went wrong. Try again."), "");
  assert.equal(authField("The account could not be created."), "");
  assert.equal(authField("That reset link is no longer valid."), "");
  assert.equal(authField(""), "");
  assert.equal(/\b(score|probability|readiness)\b/.test(JSON.stringify(authField("Enter a name."))), false);
});

test("each auth mode has one primary, and field errors sit under the control", () => {
  const signIn = slice(auth, "export function SignInScreen", "export function CreateAccountScreen");
  const create = slice(auth, "export function CreateAccountScreen", "export function ThanksScreen");
  const thanks = slice(auth, "export function ThanksScreen", "export function ForgotScreen");
  const forgot = slice(auth, "export function ForgotScreen", "export function ResetScreen");
  const reset = slice(auth, "export function ResetScreen", "const CONFIRM_KEY");
  const confirm = slice(auth, "export function ConfirmScreen", "");
  for (const mode of [signIn, create, forgot, reset]) {
    assert.equal(primaries(mode), 1);
  }
  assert.equal(primaries(thanks), 1);
  assert.equal(thanks.includes("rio-secondary"), false);
  assert.equal(primaries(confirm), 1);
  assert.match(confirm, /className="rio-secondary"/);
  assert.match(signIn, /className="rio-secondary"/);
  assert.match(auth, /aria-label=\{shown \? "Hide password" : "Show password"\}/);
  assert.match(auth, /className="rio-eye"/);
  assert.match(auth, /className="rio-auth-field-error"/);
  assert.match(auth, /authField\(error\)/);
  assert.match(css, /\.auth-screen \.rio-eye\s*\{[^}]*width:\s*44px/);
  assert.match(css, /\.auth-screen \.rio-eye\s*\{[^}]*height:\s*44px/);
  assert.match(css, /\.auth-screen \.rio-eye\s*\{[^}]*min-width:\s*44px/);
  assert.match(css, /\.auth-screen \.rio-eye\s*\{[^}]*min-height:\s*44px/);
});

test("the gate covers and the splash primary use the 16px type scale", () => {
  assert.equal(primaries(splash), 1);
  assert.match(splash, /Get started/);
  assert.match(gate, /routed === "season"[\s\S]*?className="rio-primary"/);
  assert.match(gate, /routed === "retry"[\s\S]*?className="rio-primary"/);
  assert.match(gate, /LOAD_TOO_LONG/);
  assert.equal(LOAD_TOO_LONG, "This page took too long to load.");
  assert.match(css, /\.rio-splash-go\s*\{[^}]*min-height:\s*48px/);
  const hero = readFileSync(new URL("../components/homepage-hero.css", import.meta.url), "utf8");
  assert.match(hero, /\.rio-hero-go-pill\s*\{[^}]*height:\s*62px/);
  assert.match(css, /\.rio-opening-screen \.rio-wait\s*\{[^}]*font-size:\s*var\(--fs-24\)/);
  assert.match(css, /\.auth-screen \.rio-auth-card \.rio-auth-hero h1\s*\{[^}]*font-size:\s*var\(--fs-32\)/);
  assert.match(css, /\.auth-screen \.rio-auth-card \.rio-auth-hero h1\s*\{[^}]*font-size:\s*var\(--fs-48\)/);
  assert.match(css, /\.auth-screen \.rio-auth-card \.rio-range\s*\{[^}]*font-size:\s*var\(--fs-24\)/);
  assert.match(css, /\.auth-screen \.rio-auth-card label\s*\{[^}]*font-size:\s*var\(--fs-16\)/);
});
