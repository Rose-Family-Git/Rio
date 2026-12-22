import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { navPath, parentTab, sameNavPath } from "./nav-tab.ts";

test("CLEAN-02 route map drops the query and names the parent tab", () => {
  assert.equal(navPath("/review?source=standing_link"), "/review");
  assert.equal(navPath("/session?date=2026-11-10"), "/session");
  assert.equal(navPath("/settings/"), "/settings");
  assert.equal(sameNavPath("/review", "/review?source=standing_link"), true);

  const cases: [string, ReturnType<typeof parentTab>][] = [
    ["/home", "Home"],
    ["/intro", "Home"],
    ["/start", "Home"],
    ["/heart-rate", "Home"],
    ["/easy-pace", "Home"],
    ["/watch", "Home"],
    ["/plan", "Plan"],
    ["/session?date=2026-11-10", "Plan"],
    ["/session?activity=1", "Plan"],
    ["/session?fix=laps", "Plan"],
    ["/activity", "Activity"],
    ["/library", "Library"],
    ["/stretch", "Library"],
    ["/recovery", "Library"],
    ["/core", "Library"],
    ["/foam", "Library"],
    ["/more", "More"],
    ["/past-seasons", "More"],
    ["/when-to-start", "More"],
    ["/profile", "More"],
    ["/settings", "More"],
    ["/coach-signup", "More"],
    ["/review", "More"],
    ["/review?source=standing_link", "More"],
    ["/guide", "More"],
    ["/about", "More"],
    ["/creators", "More"],
    ["/teams", "More"],
    ["/teams/team-1", "More"],
    ["/team", "More"],
    ["/team/ada-1", "More"],
    ["/admin", null],
    ["/admin/reviews", null],
    ["/admin/reviews/skew", null],
    ["/last-session", null],
    ["/ledger", null],
    ["/decisions", null],
    ["/goal", null],
    ["/next", null],
    ["/reviews", null],
    ["/reviews?sort=new&page=2", null],
    ["/unsubscribe?u=ada&s=sig", null],
  ];
  for (const [path, tab] of cases) {
    assert.equal(parentTab(path), tab, path);
  }
});

test("CLEAN-02 keeps Menu, hides Admin on the phone bar, and matches paths without a query", () => {
  const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
  const nav = readFileSync(new URL("../components/Nav.tsx", import.meta.url), "utf8");
  assert.match(nav, /rio-menu-phone/);
  assert.match(nav, /parentTab/);
  assert.match(nav, /sameNavPath/);
  assert.match(css, /\.rio-links > a\[href="\/team"\] \{ display: none; \}/);
  assert.match(css, /\.rio-links > a\[href="\/admin"\] \{ display: none; \}/);
  assert.match(css, /@media \(max-width: 720px\)[\s\S]*?\.rio-links \{[\s\S]*?grid-template-columns: repeat\(6, minmax\(0, 1fr\)\);/);
});
