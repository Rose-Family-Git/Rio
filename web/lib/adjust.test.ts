import assert from "node:assert/strict";
import test from "node:test";

import { ADJUST_COPY, adjustLine, missedCardLine } from "./adjust.ts";

test("adjust copy does not name a score", () => {
  const text = Object.values(ADJUST_COPY).join("\n").toLowerCase();
  for (const word of ["score", "probability", "readiness"]) {
    assert.equal(text.includes(word), false, word);
  }
});

test("adjust lines follow the reason", () => {
  assert.equal(adjustLine("eased_one_step"), ADJUST_COPY.eased);
  assert.equal(adjustLine("session_skipped"), ADJUST_COPY.skipped);
  assert.equal(adjustLine("undo_refused"), ADJUST_COPY.undoOnly);
  assert.equal(adjustLine("adapt_race_day"), ADJUST_COPY.moveStays);
  assert.equal(missedCardLine({ skipped: true }, []), ADJUST_COPY.skipped);
  assert.equal(missedCardLine(null, ["missed_moved"]), ADJUST_COPY.moved);
  assert.equal(missedCardLine({ missed: true }, []), ADJUST_COPY.missed);
});
