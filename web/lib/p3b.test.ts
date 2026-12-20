import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

test("frequent controls are taller than the 44px hit, and the account order stays", () => {
  const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
  const nav = readFileSync(new URL("../components/Nav.tsx", import.meta.url), "utf8");
  const home = readFileSync(new URL("../components/HomeView.tsx", import.meta.url), "utf8");

  assert.match(nav, /Settings[\s\S]*?Profile[\s\S]*?Start session[\s\S]*?Log out/);
  assert.match(css, /\.rio-overflow-panel \.rio-start-session,\s*\.rio-overflow-panel \.rio-logout,\s*\.rio-overflow-panel \.rio-account-link \{[\s\S]*?min-height: 44px/);
  assert.match(css, /\.rio-overflow-panel \.rio-start-session \{ min-height: 52px; \}/);
  assert.match(css, /\.rio-quick a\.rio-frequent \{ min-height: 52px/);
  assert.match(css, /\.rio-watchless \.rio-done-row \.rio-primary \{[\s\S]*?min-height: 52px/);
  assert.match(css, /\.rio-result input, \.rio-file select \{[\s\S]*?min-height: 44px/);
  assert.match(css, /\.rio-watchless input \{[^}]*min-height: 44px/);
  assert.match(css, /\.rio-zone-edit input \{[\s\S]*?min-height: 44px/);
  assert.match(css, /@media \(min-width: 721px\) \{[\s\S]*?\.rio-links a, \.rio-logout, \.rio-subnav a \{[\s\S]*?min-height: 44px/);
  assert.equal(home.includes("rio-quick"), false);
});
