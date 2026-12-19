import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const enhance = readFileSync(new URL("../app/enhance.css", import.meta.url), "utf8");
const save = readFileSync(new URL("../components/present/SaveLabel.tsx", import.meta.url), "utf8");
const settings = readFileSync(new URL("../components/SettingsView.tsx", import.meta.url), "utf8");
const session = readFileSync(new URL("../components/SessionView.tsx", import.meta.url), "utf8");
const home = readFileSync(new URL("../components/HomeView.tsx", import.meta.url), "utf8");

test("the save tick moves with opacity and transform", () => {
  assert.match(enhance, /@keyframes rio-tick-in\s*\{[^}]*opacity:\s*0/);
  assert.match(enhance, /@keyframes rio-tick-in\s*\{[^}]*transform:\s*scale\(0\.6\)/);
  assert.equal(enhance.includes("rio-draw"), false);
  assert.equal(/@keyframes rio-tick-in\s*\{[^}]*stroke-dashoffset/.test(enhance), false);
  assert.match(save, /role="status"/);
});

test("exclusive choices use one segmented control", () => {
  assert.match(settings, /legend>Pace units<\/legend>\s*<div className="rio-segments">/);
  assert.match(settings, /legend>Default start date<\/legend>\s*<div className="rio-segments">/);
  assert.match(settings, /legend>Date format<\/legend>\s*<div className="rio-segments">/);
  assert.match(settings, /<Toast text=\{choiceSaved \? "Saved" : ""\} \/>/);
  assert.match(readFileSync(new URL("../components/Toast.tsx", import.meta.url), "utf8"), /role="status"/);
  assert.match(enhance, /\.rio-v3 \.rio-segments label:has\(input:checked\)/);
  assert.equal(session.includes('aria-label="How it felt"'), false);
  assert.equal(home.includes('aria-label="How it felt"'), false);
  assert.match(enhance, /\.rio-v3 \.rio-done-choices button\[aria-pressed="true"\]/);
});
