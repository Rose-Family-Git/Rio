import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { coachChangeHeading, defaultShare, healthTogether, joinAllowed, withHealth } from "./team.ts";

const join = readFileSync(new URL("../components/JoinTeam.tsx", import.meta.url), "utf8");
const yours = readFileSync(new URL("../components/YourTeam.tsx", import.meta.url), "utf8");
const settings = readFileSync(new URL("../components/SettingsView.tsx", import.meta.url), "utf8");
const signup = readFileSync(new URL("../components/AuthScreen.tsx", import.meta.url), "utf8");
const page = readFileSync(new URL("../app/teams/[[...slug]]/page.tsx", import.meta.url), "utf8");
const settingsPage = readFileSync(new URL("../app/settings/page.tsx", import.meta.url), "utf8");
const createPage = readFileSync(new URL("../app/create-account/page.tsx", import.meta.url), "utf8");

test("health shares start off and move together", () => {
  const share = defaultShare();
  assert.equal(share.plan, true);
  assert.equal(share.results, true);
  assert.equal(share.health, false);
  assert.equal(share.heart_rate, false);
  assert.equal(share.injuries, false);
  assert.equal(share.recovery, false);
  assert.equal(healthTogether(share), true);
  const on = withHealth(share, true);
  assert.equal(on.heart_rate && on.injuries && on.recovery && on.health, true);
  assert.equal(healthTogether({ ...share, heart_rate: true }), false);
});

test("joining is blocked until the 18+ box is checked", () => {
  assert.equal(joinAllowed(false, "JOIN2345"), false);
  assert.equal(joinAllowed(true, "SHORT"), false);
  assert.equal(joinAllowed(true, "JOIN2345"), true);
  assert.equal(joinAllowed(true, "JOIN 234"), false);
});

test("the join form and Your team section are behind the teams flag", () => {
  assert.match(join, /I am 18 or older/);
  assert.match(join, /disabled=\{!ready/);
  assert.match(join, /Heart rate/);
  assert.match(join, /Injuries/);
  assert.match(join, /Recovery routines/);
  assert.match(join, /withHealth/);
  assert.match(yours, /Leave team/);
  assert.match(yours, /Pending proposals/);
  assert.match(yours, /Notes/);
  assert.match(yours, /item\.body/);
  assert.match(yours, /coachChangeHeading/);
  assert.match(yours, /teams/);
  assert.match(settings, /teams/);
  assert.match(settings, /Your team/);
  assert.match(settings, /<YourTeam/);
  assert.match(settingsPage, /teamsEnabled\(\)/);
  assert.match(signup, /<JoinTeam/);
  assert.match(createPage, /teamsEnabled\(\)/);
  assert.match(page, /teamsEnabled/);
  assert.match(page, /notFound\(\)/);
  assert.equal(coachChangeHeading("Coach"), "What Coach changed");
  assert.equal(coachChangeHeading("  "), "What your coach changed");
  for (const source of [join, yours, settings]) {
    assert.equal(source.includes("probability"), false);
    assert.equal(source.includes("readiness"), false);
  }
});
