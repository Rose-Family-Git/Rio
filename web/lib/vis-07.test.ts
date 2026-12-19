import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { feedbackSurface } from "./feedback.ts";

const css = readFileSync(new URL("../app/vis-07.css", import.meta.url), "utf8");
const layout = readFileSync(new URL("../app/layout.tsx", import.meta.url), "utf8");
const settings = readFileSync(new URL("../components/SettingsView.tsx", import.meta.url), "utf8");
const toast = readFileSync(new URL("../components/Toast.tsx", import.meta.url), "utf8");
const coach = readFileSync(new URL("../components/CoachDialog.tsx", import.meta.url), "utf8");

test("a finished action is a toast and a choice is a modal", () => {
  assert.equal(feedbackSurface("done"), "toast");
  assert.equal(feedbackSurface("choice"), "modal");
  assert.equal(feedbackSurface("field"), "inline");
  assert.equal(/\b(score|probability|readiness)\b/.test(css + toast + settings), false);
});

test("button hover is color only, on a fine pointer, and does not move", () => {
  assert.match(css, /@media \(hover: hover\) and \(pointer: fine\)/);
  assert.match(css, /html button\.rio-primary:hover:not\(:active\):not\(\.rio-race-button\)[\s\S]*?transform: none;/);
  assert.match(css, /background-color: var\(--button-hover\)/);
  assert.match(css, /html button\.rio-secondary:hover:not\(:active\):not\(:disabled\)[\s\S]*?background: var\(--tag\)/);
  assert.match(css, /html \.rio-v3 a\.rio-primary\.rio-race-button:hover:not\(:active\)[\s\S]*?color: var\(--on-race\)/);
  assert.equal(css.includes("translate3d"), false);
  assert.equal(css.includes(".rio-eye"), false);
  const start = css.indexOf("@media (hover: hover) and (pointer: fine)");
  const hover = css.slice(start, css.indexOf("/* Appearance", start));
  assert.equal(hover.includes("padding:"), false);
  assert.equal(hover.includes("margin:"), false);
  assert.equal(hover.includes("border-width"), false);
});

test("the toast stays opaque and the theme change does not mix colors", () => {
  assert.match(css, /@keyframes rio-toast-in \{[^}]*translate:[^}]*\}/);
  const frames = css.slice(css.indexOf("@keyframes rio-toast-in"), css.indexOf(".rio-toast { animation: none"));
  assert.equal(frames.includes("opacity"), false);
  assert.match(css, /\.rio-toast \{[^}]*background: var\(--nav\)/);
  assert.match(css, /\.rio-toast \{[^}]*color: var\(--on-nav\)/);
  assert.match(css, /\.rio-toast \{[^}]*font-size: var\(--fs-16\)/);
  assert.match(css, /\.rio-toast \{[^}]*min-height: 44px/);
  assert.match(css, /html\.theme-fade,\s*html\.theme-fade \* \{\s*transition: none !important;\s*\}/);
});

test("the theme control matches the segment metrics and a save uses the toast", () => {
  assert.match(css, /html \.page-settings \.rio-appearance label \{[^}]*font-size: var\(--fs-16\)/);
  assert.match(css, /html \.page-settings \.rio-appearance label \{[^}]*min-height: 44px/);
  assert.match(css, /html \.page-settings \.rio-appearance label \{[^}]*min-width: 44px/);
  assert.match(layout, /import "\.\/vis-07\.css"/);
  assert.match(settings, /<Toast text=\{choiceSaved \? "Saved" : ""\} \/>/);
  assert.equal(settings.includes("rio-save-status"), false);
  assert.match(toast, /data-surface="toast"/);
  assert.match(toast, /role="status"/);
  assert.equal(toast.includes("aria-modal"), false);
  assert.match(coach, /data-surface=\{feedbackSurface\("choice"\)\}/);
  assert.match(coach, /aria-modal="true"/);
});
