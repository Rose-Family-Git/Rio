import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { reviewsEnabled, reviewsHoldMedical, teamsEnabled } from "./flags.ts";

const here = dirname(fileURLToPath(import.meta.url));

test("only true or 1 turns teams on", () => {
  assert.equal(teamsEnabled("true"), true);
  assert.equal(teamsEnabled("TRUE"), true);
  assert.equal(teamsEnabled(" true "), true);
  assert.equal(teamsEnabled("1"), true);
  assert.equal(teamsEnabled("false"), false);
  assert.equal(teamsEnabled("yes"), false);
  assert.equal(teamsEnabled("on"), false);
  assert.equal(teamsEnabled(""), false);
  assert.equal(teamsEnabled(null), false);
});

test("an unset teams variable stays off", () => {
  const previous = process.env.NEXT_PUBLIC_RIO_TEAMS_ENABLED;
  delete process.env.NEXT_PUBLIC_RIO_TEAMS_ENABLED;
  try {
    assert.equal(teamsEnabled(), false);
    process.env.NEXT_PUBLIC_RIO_TEAMS_ENABLED = "true";
    assert.equal(teamsEnabled(), true);
    process.env.NEXT_PUBLIC_RIO_TEAMS_ENABLED = "1";
    assert.equal(teamsEnabled(), true);
  } finally {
    if (previous === undefined) delete process.env.NEXT_PUBLIC_RIO_TEAMS_ENABLED;
    else process.env.NEXT_PUBLIC_RIO_TEAMS_ENABLED = previous;
  }
});

test("reviews are on when the env is unset, and medical hold stays off", () => {
  const enabled = process.env.REVIEWS_ENABLED;
  const hold = process.env.REVIEWS_HOLD_MEDICAL;
  delete process.env.REVIEWS_ENABLED;
  delete process.env.REVIEWS_HOLD_MEDICAL;
  try {
    assert.equal(reviewsEnabled(), true);
    assert.equal(reviewsEnabled(""), true);
    assert.equal(reviewsEnabled("on"), true);
    assert.equal(reviewsEnabled("off"), false);
    assert.equal(reviewsEnabled("0"), false);
    assert.equal(reviewsEnabled("false"), false);
    assert.equal(reviewsEnabled("OFF"), false);
    assert.equal(reviewsHoldMedical(), false);
    assert.equal(reviewsHoldMedical(""), false);
    assert.equal(reviewsHoldMedical("off"), false);
    assert.equal(reviewsHoldMedical("on"), true);
    assert.equal(reviewsHoldMedical("1"), true);
    assert.equal(reviewsHoldMedical("true"), true);
    assert.equal(reviewsHoldMedical("TRUE"), true);
    assert.equal(reviewsHoldMedical(null), false);
  } finally {
    if (enabled === undefined) delete process.env.REVIEWS_ENABLED;
    else process.env.REVIEWS_ENABLED = enabled;
    if (hold === undefined) delete process.env.REVIEWS_HOLD_MEDICAL;
    else process.env.REVIEWS_HOLD_MEDICAL = hold;
  }
});

test("the flag off hides /reviews and the review card", () => {
  const flags = readFileSync(join(here, "flags.ts"), "utf8");
  const page = readFileSync(join(here, "../app/reviews/page.tsx"), "utf8");
  const form = readFileSync(join(here, "../app/review/page.tsx"), "utf8");
  const home = readFileSync(join(here, "../components/HomeView.tsx"), "utf8");
  const landing = readFileSync(join(here, "../components/ReviewsLanding.tsx"), "utf8");
  const nav = readFileSync(join(here, "../components/Nav.tsx"), "utf8");
  assert.match(flags, /export function reviewsEnabled/);
  assert.match(flags, /export function reviewsHoldMedical/);
  assert.match(flags, /Lawyer notes are not read/);
  assert.equal(flags.includes("lawyer-notes"), false);
  assert.match(page, /reviewsEnabled/);
  assert.match(page, /notFound\(\)/);
  assert.match(form, /reviewsEnabled/);
  assert.match(form, /notFound\(\)/);
  assert.match(home, /showReviews && reviewPrompt !== "closed"/);
  assert.match(landing, /reviewsEnabled\(\)/);
  assert.match(nav, /useReviewsEnabled/);
  for (const source of [flags, page, form, home, landing, nav]) {
    assert.equal(/\bscore\b|\bprobability\b|\breadiness\b/.test(source), false);
  }
});

test("every /teams page calls notFound when the public flag is off", () => {
  const page = readFileSync(join(here, "../app/teams/[[...slug]]/page.tsx"), "utf8");
  assert.match(page, /teamsEnabled/);
  assert.match(page, /notFound\(\)/);
  assert.doesNotMatch(page, /\bscore\b|\bprobability\b|\breadiness\b/);
});
