import assert from "node:assert/strict";
import test from "node:test";
import { QUEUE_REASONS, daysLeftLabel } from "./review-queue.ts";

test("days left is a count, and one day is singular", () => {
  assert.equal(daysLeftLabel(14), "14 days left");
  assert.equal(daysLeftLabel(1), "1 day left");
  assert.equal(daysLeftLabel(0), "0 days left");
  assert.equal(daysLeftLabel(-3), "0 days left");
  assert.equal(daysLeftLabel(1.5), "0 days left");
  assert.equal(daysLeftLabel("14"), "0 days left");
});

test("the remove reasons are the one list, with no score", () => {
  assert.deepEqual(
    QUEUE_REASONS.map((reason) => reason.id),
    ["link", "personal", "abuse", "confidential", "fake", "medical"],
  );
  const text = JSON.stringify(QUEUE_REASONS);
  assert.equal(text.includes("score"), false);
  assert.equal(text.includes("probability"), false);
  assert.equal(text.includes("readiness"), false);
});
