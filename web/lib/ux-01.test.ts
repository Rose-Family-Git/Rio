import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

test("UX-01 phone nav is five tabs, in-flow pills, and hidden scrollbars", () => {
  const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
  const enhance = readFileSync(new URL("../app/enhance.css", import.meta.url), "utf8");
  const nav = readFileSync(new URL("../components/Nav.tsx", import.meta.url), "utf8");
  const more = readFileSync(new URL("../components/MoreView.tsx", import.meta.url), "utf8");

  assert.match(nav, /const PHONE_NAV = \[\s*\{ href: "\/home", label: "Home" \},\s*\{ href: "\/plan", label: "Plan" \},\s*\{ href: "\/activity", label: "Activity" \},\s*\{ href: "\/library", label: "Library" \},\s*\{ href: "\/more", label: "More" \},/);
  assert.match(nav, /phone\s*\?\s*PHONE_NAV/);
  assert.match(nav, /href: "\/team", label: "Team"/);
  assert.match(more, /href: "\/team", label: "Team"/);
  assert.match(css, /@media \(max-width: 720px\)[\s\S]*?\.rio-subnav \{[\s\S]*?position: relative;/);
  assert.match(css, /@media \(max-width: 720px\)[\s\S]*?\.rio-subnav \{[\s\S]*?scrollbar-width: none;/);
  const phoneFixes = readFileSync(new URL("../app/phone-fixes.css", import.meta.url), "utf8");
  assert.match(phoneFixes, /\.rio-subnav \{[\s\S]*?flex-wrap: wrap;/);
  assert.match(phoneFixes, /\.rio-links > \.rio-overflow \{[\s\S]*?display: none;/);
  assert.match(css, /\.rio-links > a\[href="\/team"\] \{ display: none; \}/);
  const phone = css.slice(css.indexOf("@media (max-width: 720px)"));
  const subnav = phone.slice(phone.indexOf(".rio-subnav {"), phone.indexOf(".rio-subnav a {"));
  assert.equal(subnav.includes("position: fixed"), false);
  assert.equal(subnav.includes("bottom: calc(var(--rio-bottom-bar)"), false);
  assert.match(enhance, /\.rio-v3 \.rio-settings-index \{[\s\S]*?scrollbar-width: none;/);
  assert.match(enhance, /\.rio-v3 \.rio-phase-bar \{[\s\S]*?scrollbar-width: none;/);
  assert.match(enhance, /\.rio-v3 \.rio-phase-bar::\-webkit-scrollbar \{ display: none; \}/);
  assert.match(enhance, /\.rio-v3 \.rio-settings-index::\-webkit-scrollbar \{ display: none; \}/);
});
