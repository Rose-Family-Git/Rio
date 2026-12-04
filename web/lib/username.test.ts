import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { usernameProblem } from "./username.ts";

test("a username is letters and digits with one letter", () => {
  assert.equal(usernameProblem("lane4"), "");
  assert.equal(usernameProblem("Lane4"), "");
  assert.equal(usernameProblem(""), "Use 1 to 40 letters and digits, and include a letter.");
  assert.equal(usernameProblem("1234"), "Use 1 to 40 letters and digits, and include a letter.");
  assert.equal(usernameProblem("lane 4"), "Use 1 to 40 letters and digits, and include a letter.");
  assert.equal(usernameProblem("a".repeat(41)), "Use 1 to 40 letters and digits, and include a letter.");
});

test("sign-up ends with the username field and home does not greet with the account name", () => {
  const screen = readFileSync(new URL("../components/AuthScreen.tsx", import.meta.url), "utf8");
  const home = readFileSync(new URL("../components/HomeView.tsx", import.meta.url), "utf8");
  const settings = readFileSync(new URL("../components/SettingsView.tsx", import.meta.url), "utf8");
  assert.ok(screen.indexOf('htmlFor="password"') < screen.lastIndexOf('htmlFor="username"'));
  assert.match(screen, /created\.needs_username/);
  assert.match(home, /preferred \|\| handle/);
  assert.equal(home.includes("display_name"), false);
  assert.match(settings, /Pick a username/);
  assert.match(settings, /Your name is not shown/);
});
