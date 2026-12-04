import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { homeGreeting, homePlanTitle } from "./home-name.ts";
import { shownName } from "./settings.ts";

test("no name is Welcome back and Your plan", () => {
  assert.equal(homeGreeting(""), "Welcome back");
  assert.equal(homeGreeting("   "), "Welcome back");
  assert.equal(homePlanTitle(""), "Your plan");
  assert.equal(homePlanTitle("   "), "Your plan");
});

test("a set name is Hey, Alex and Alex's plan", () => {
  assert.equal(homeGreeting("Alex"), "Hey, Alex");
  assert.equal(homeGreeting("  Alex  "), "Hey, Alex");
  assert.equal(homePlanTitle("Alex"), "Alex's plan");
  const nick = shownName("Alexander", "Alex");
  assert.equal(homeGreeting(nick), "Hey, Alex");
  assert.equal(homePlanTitle(nick), "Alex's plan");
  const blank = shownName("", "  ");
  assert.equal(homeGreeting(blank), "Welcome back");
  assert.equal(homePlanTitle(blank), "Your plan");
});

test("Home draws both lines from the athlete name", () => {
  const home = readFileSync(new URL("../components/HomeView.tsx", import.meta.url), "utf8");
  assert.match(home, /homeGreeting\(name\)/);
  assert.match(home, /homePlanTitle\(name\)/);
  assert.match(home, /username/);
  assert.equal(home.includes("display_name"), false);
  assert.equal(home.includes("home.hello"), false);
});
