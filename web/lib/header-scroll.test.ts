import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { HEADER_HIDE_AFTER, HEADER_SCROLL_SLOP, stepHeaderScroll, type HeaderScroll } from "./header-scroll.ts";

const shown: HeaderScroll = { hidden: false, anchorY: 0 };

test("H1 a phone hides the header once the page moves down past the bar", () => {
  const next = stepHeaderScroll(shown, HEADER_HIDE_AFTER + HEADER_SCROLL_SLOP + 1, true);
  assert.equal(next.hidden, true);
  assert.equal(next.anchorY, HEADER_HIDE_AFTER + HEADER_SCROLL_SLOP + 1);
});

test("H2 a phone shows the header again when the page moves up", () => {
  const hidden = stepHeaderScroll(shown, 400, true);
  assert.equal(hidden.hidden, true);
  const back = stepHeaderScroll(hidden, 400 - HEADER_SCROLL_SLOP - 1, true);
  assert.equal(back.hidden, false);
  assert.ok(back.anchorY > 0, "the bar returns before the page is back at the top");
});

test("H3 the header stays visible at the top and through a short move", () => {
  assert.equal(stepHeaderScroll(shown, 0, true).hidden, false);
  assert.equal(stepHeaderScroll(shown, -20, true).hidden, false);
  assert.equal(stepHeaderScroll(shown, HEADER_HIDE_AFTER, true).hidden, false);
  assert.equal(stepHeaderScroll({ hidden: false, anchorY: 80 }, 80 + HEADER_SCROLL_SLOP, true).hidden, false);
  const parked = stepHeaderScroll(shown, 40, true);
  assert.equal(parked, shown);
});

test("H4 a wide screen keeps the header visible", () => {
  const down = stepHeaderScroll(shown, 800, false);
  assert.equal(down.hidden, false);
  const hiddenOnPhone = stepHeaderScroll(shown, 800, true);
  const widened = stepHeaderScroll(hiddenOnPhone, 800, false);
  assert.equal(widened.hidden, false);
});

test("H5 and H6 the phone bar moves on transform only, and the bottom bar is outside that move", () => {
  const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
  const enhance = readFileSync(new URL("../app/enhance.css", import.meta.url), "utf8");
  assert.match(css, /@media \(max-width: 720px\)[\s\S]*?\.rio-nav\.is-away \.rio-nav-top \{ transform: translate3d\(0, -100%, 0\); \}/);
  assert.equal(css.includes(".rio-nav.is-away { transform"), false);
  assert.match(css, /@media \(max-width: 720px\)[\s\S]*?\.rio-links \{[\s\S]*?position: fixed;/);
  assert.match(css, /transition: transform var\(--rio-dur-m\) var\(--rio-ease-move\)/);
  assert.match(
    enhance,
    /@media \(prefers-reduced-motion: reduce\)[\s\S]*?\.rio-nav-top \{[\s\S]*?transition-property: none !important;/,
  );
});
