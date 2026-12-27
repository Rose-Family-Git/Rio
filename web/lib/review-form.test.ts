import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  HELD_DETAIL,
  HELD_HEADING,
  LIVE_HEADING,
  HIDDEN_FIELD,
  hiddenFieldName,
  postingAs,
  prProblem,
  reviewPhase,
  reviewTextProblem,
  savedStars,
  starLabel,
  starsProblem,
} from "./review-form.ts";

test("the form posts as the username and starts with empty equal stars", () => {
  assert.equal(postingAs("lane4"), "Posting as lane4");
  assert.equal(postingAs("  "), "");
  assert.equal(starLabel(1), "1 star");
  assert.equal(starLabel(5), "5 stars");
  assert.equal(starsProblem(null), "Choose a star rating.");
  assert.equal(starsProblem(3), "");
  assert.equal(reviewTextProblem("  "), "Write a review from 1 to 500 characters.");
  assert.equal(reviewTextProblem("A clear season."), "");
  assert.equal(prProblem(""), "");
  assert.equal(prProblem("  "), "");
  assert.equal(prProblem("2:05"), "");
  assert.equal(prProblem("1:75"), "That is not a time.");
  assert.match(prProblem("0:30"), /An 800 is between/);
  assert.equal(HIDDEN_FIELD, "rio_hp_field");
  assert.equal(hiddenFieldName("rio_hp_field"), "rio_hp_field");
  assert.equal(hiddenFieldName("website"), "website");
  assert.equal(hiddenFieldName(""), "rio_hp_field");
  assert.equal(hiddenFieldName("Website"), "rio_hp_field");
  assert.equal(savedStars(4), 4);
  assert.equal(savedStars(null), null);
  assert.equal(savedStars(0), null);
});

test("published is live and every other stored code is held", () => {
  assert.equal(reviewPhase(null, false), "form");
  assert.equal(reviewPhase("published", true), "live");
  assert.equal(LIVE_HEADING, "Thanks, it's live");
  for (const code of ["held_medical", "link", "personal", "abuse", "confidential", "fake", "medical"]) {
    assert.equal(reviewPhase(code, true), "held", code);
  }
  assert.equal(HELD_HEADING, "Held");
  assert.equal(HELD_DETAIL, "This review is held and is not on the public page.");
});

test("the form has labels, a radiogroup, and reduced motion, and no captcha or score", () => {
  const form = readFileSync(new URL("../components/ReviewForm.tsx", import.meta.url), "utf8");
  const rules = readFileSync(new URL("./review-form.ts", import.meta.url), "utf8");
  const css = readFileSync(new URL("../app/review/review.css", import.meta.url), "utf8");
  const joined = `${form}\n${rules}`;
  assert.match(joined, /Posting as/);
  assert.match(form, /postingAs\(username\)/);
  assert.match(form, /role="radiogroup"/);
  assert.match(form, /Star rating/);
  assert.match(joined, /Thanks, it's live/);
  assert.match(joined, /This review is held and is not on the public page/);
  assert.match(form, /800, optional/);
  assert.match(form, /data-lpignore="true"/);
  assert.match(form, /data-1p-ignore/);
  assert.match(form, /savedStars\(mine\.review\.stars\)/);
  assert.equal(form.includes("setStars(null)"), false);
  assert.equal(form.includes("captcha"), false);
  assert.equal(form.includes("score"), false);
  assert.equal(form.includes("probability"), false);
  assert.equal(form.includes("readiness"), false);
  assert.match(css, /prefers-reduced-motion:\s*reduce/);
  assert.match(css, /\.rio-review-star \{[\s\S]*?width:\s*44px/);
  assert.match(css, /\.rio-review-star \{[\s\S]*?height:\s*44px/);
  assert.equal(/\.rio-review-star[\s\S]*?transform:\s*scale/.test(css), false);
});
