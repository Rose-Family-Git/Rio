import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { controlClass, dayRoleSentences, homeAction, phaseSentence, phaseStat, workoutCardLine } from "./vis-11.ts";

const home = readFileSync(new URL("../components/HomeView.tsx", import.meta.url), "utf8");
const start = readFileSync(new URL("../components/StartForm.tsx", import.meta.url), "utf8");
const intro = readFileSync(new URL("../components/IntroGuide.tsx", import.meta.url), "utf8");
const heart = readFileSync(new URL("../components/HeartRateForm.tsx", import.meta.url), "utf8");
const css = readFileSync(new URL("../components/vis-11.css", import.meta.url), "utf8");

test("the phase is a sentence, and the label stays a different string", () => {
  assert.equal(phaseSentence("Speed endurance takes the lead. This is the work that holds race pace when it hurts.", "Phase 4 — Speed endurance arrives"), "Speed endurance takes the lead. This is the work that holds race pace when it hurts.");
  assert.equal(phaseStat("Speed endurance takes the lead. This is the work that holds race pace when it hurts.", "Phase 4 — Speed endurance arrives"), "Speed endurance takes the lead.");
  assert.equal(phaseSentence("Speed endurance takes the lead.", "Phase 4 — Speed endurance arrives"), "Speed endurance takes the lead.");
  assert.equal(phaseSentence("Speed endurance takes the lead", "Phase 4 — Speed endurance arrives"), "Speed endurance takes the lead.");
  assert.equal(phaseSentence("", "Phase 4 — Speed endurance arrives"), "Speed endurance arrives.");
  assert.equal(phaseSentence(undefined, "Phase 8 — Taper"), "Taper.");
  assert.equal(phaseSentence("", ""), "");
  assert.equal(phaseSentence("", "—"), "");
  assert.equal(/\b(score|probability|readiness)\b/.test(phaseSentence("Speed endurance takes the lead.", "")), false);
});

test("day cards and phase days use concrete sentences", () => {
  assert.deepEqual(
    dayRoleSentences([
      { day: "Monday", role: "easy" },
      { day: "Tuesday", role: "hard" },
      { day: "Wednesday", role: "easy" },
      { day: "Thursday", role: "hard" },
      { day: "Friday", role: "off" },
      { day: "Saturday", role: "long" },
      { short: "Sun", role: "race" },
    ]),
    [
      "Tuesday and Thursday are hard.",
      "Monday and Wednesday are easy.",
      "Saturday is the long run.",
      "Sun is the race.",
      "Friday is off.",
    ],
  );
  assert.deepEqual(dayRoleSentences([{ short: "Tue", role: "hard" }]), ["Tue is hard."]);
  assert.deepEqual(dayRoleSentences([{ day: "Monday", role: "mystery" }]), []);
  assert.equal(workoutCardLine("Wednesday", "Rest day"), "Wednesday is a rest day.");
  assert.equal(workoutCardLine("Tuesday", "6 × 400 m near goal 800 pace, 90 s rest"), "Tuesday is 6 × 400 m near goal 800 pace, 90 s rest.");
  assert.equal(workoutCardLine("Tuesday", "—"), "");
  assert.equal(workoutCardLine("", "Rest day"), "");
});

test("each home state names one action, and race day keeps the gold button", () => {
  const base = { error: false, review: false, broken: false, hasSeason: true, hasNext: true, heartPrompt: false };
  assert.equal(homeAction({ ...base, error: true, review: true }), "retry");
  assert.equal(homeAction({ ...base, review: true }), "review");
  assert.equal(homeAction({ ...base, broken: true, hasSeason: false, hasNext: false }), "none");
  assert.equal(homeAction({ ...base, broken: true, hasSeason: false, hasNext: false, heartPrompt: true }), "heart");
  assert.equal(homeAction({ ...base, hasSeason: false, hasNext: false }), "generate");
  assert.equal(homeAction(base), "workout");
  assert.equal(homeAction({ ...base, hasNext: false, heartPrompt: true }), "heart");
  assert.equal(homeAction({ ...base, hasNext: false }), "none");
  assert.equal(controlClass("workout", "workout", true), "rio-primary rio-race-button");
  assert.equal(controlClass("review", "workout", true), "rio-primary rio-race-button");
  assert.equal(controlClass("retry", "workout", true), "rio-secondary");
  assert.equal(controlClass("review", "workout", false), "rio-secondary");
  assert.equal(controlClass("review", "heart"), "rio-secondary");
  assert.equal(controlClass("workout", "heart"), "rio-secondary");
  assert.equal(controlClass("workout", "workout"), "rio-primary");
  assert.equal(controlClass("generate", "generate"), "rio-primary");
  assert.equal(controlClass("generate", "heart"), "rio-secondary");
  assert.equal(controlClass("heart", "heart"), "rio-primary");
  assert.equal(controlClass("none", "heart"), "rio-secondary");
});

test("Home, Start, Intro, and Heart rate each keep one primary in a state", () => {
  assert.match(home, /controlClass\(action, "workout", button\.tone === "race"\)/);
  assert.match(home, /className="rio-secondary" onClick=\{done\}/);
  assert.match(home, /className="rio-secondary" onClick=\{\(\) => send\(false\)\}/);
  assert.match(home, /className="rio-secondary" onClick=\{\(\) => window\.location\.assign\(connectUrl\)\}/);
  assert.match(home, /<p className="rio-empty">—<\/p>/);
  assert.match(home, /Try again/);
  assert.match(home, /className="rio-primary"/);
  assert.equal(start.match(/rio-primary/g)?.length, 1);
  assert.match(start, /Generate season plan/);
  assert.match(start, /Use this season/);
  assert.match(start, /className="rio-secondary"/);
  assert.equal(intro.match(/rio-primary/g)?.length, 1);
  assert.match(intro, /className="rio-secondary"/);
  const onboarding = heart.slice(heart.indexOf('mode === "onboarding"'), heart.indexOf("mode === \"settings\" && noMonitor"));
  const easy = heart.slice(heart.indexOf('mode === "settings" && noMonitor'));
  assert.equal(onboarding.match(/rio-primary/g)?.length, 1);
  assert.equal(easy.match(/rio-primary/g)?.length, 1);
  assert.match(heart, /filledCheckLine\(showIntervals\)/);
});

test("these pages use the four type sizes on a 16px rhythm", () => {
  assert.match(css, /\.page-start\.rio-vis11 \.rio-start-hero h1,[\s\S]*?\{[^}]*font-size:\s*var\(--fs-32\)/);
  assert.match(css, /\.rio-vis11 \.rio-intro h1,[\s\S]*?\{[^}]*font-size:\s*var\(--fs-32\)/);
  assert.match(css, /\.page-heart\.rio-vis11 \.rio-hero h1\s*\{[^}]*font-size:\s*var\(--fs-32\)/);
  assert.match(css, /min-width:\s*768px[\s\S]*font-size:\s*var\(--fs-48\)/);
  assert.match(css, /\.page-home\.rio-vis11 \.rio-phase-sentence\s*\{[^}]*font-size:\s*var\(--fs-24\)/);
  assert.match(css, /\.page-home\.rio-vis11 \.rio-card-line\s*\{[^}]*font-size:\s*var\(--fs-16\)/);
  assert.match(css, /min-height:\s*48px/);
  assert.match(css, /\.rio-v3 a\.rio-primary\.rio-race-button/);
  assert.equal(css.includes("globals.css"), false);
});
