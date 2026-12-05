import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  PROMPT_DETAIL,
  PROMPT_DISMISS,
  PROMPT_HEADING,
  PROMPT_WRITE,
  SKEW_MINIMUM,
  promptCopy,
  showDistribution,
  starShare,
} from "./review-prompt.ts";

test("the card copy does not change with a session", () => {
  const copy = promptCopy();
  assert.deepEqual(copy, promptCopy());
  assert.equal(copy.heading, PROMPT_HEADING);
  assert.equal(copy.detail, PROMPT_DETAIL);
  assert.equal(copy.write, PROMPT_WRITE);
  assert.equal(copy.dismiss, PROMPT_DISMISS);
  assert.equal(copy.detail.includes("session"), false);
  const card = readFileSync(new URL("../components/ReviewPrompt.tsx", import.meta.url), "utf8");
  const rules = readFileSync(new URL("./review-prompt.ts", import.meta.url), "utf8");
  const joined = `${card}\n${rules}`;
  for (const word of ["actuals", "marks", "rpe", "smashing", "not_hitting", "splits", "pace"]) {
    assert.equal(joined.includes(word), false, word);
  }
  assert.match(card, /promptCopy\(\)/);
  assert.match(card, /copy\.dismiss/);
  assert.equal(PROMPT_DISMISS, "Don't ask again");
});

test("a distribution needs at least 30 reviews", () => {
  assert.equal(showDistribution(SKEW_MINIMUM - 1, true), false);
  assert.equal(showDistribution(SKEW_MINIMUM, false), false);
  assert.equal(showDistribution(SKEW_MINIMUM, true), true);
  assert.equal(starShare(15, SKEW_MINIMUM), 50);
  assert.equal(starShare(15, SKEW_MINIMUM - 1), 0);
});
