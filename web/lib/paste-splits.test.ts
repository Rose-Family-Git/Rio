import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  PASTE_CHIPS_LABEL,
  PASTE_CONFIRM,
  PASTE_EMPTY_NOTE,
  PASTE_HINT,
  PASTE_LABEL,
  PASTE_TOO_MANY,
  PASTE_UNCONFIRMED,
  confirmedPasteValues,
  pasteCountMessage,
  pasteStatusNote,
  placePaste,
  readPastedSplits,
} from "./paste-splits.ts";
import { PASTE_EMPTY, PASTE_NOT_TEXT, PASTE_SPLIT, PASTE_SPLITS, TimeParseError, readPaste } from "./time-parse.ts";

type Split = { text: string; seconds: string; reason: string };
type Paste = { text: string; reason: string; splits: Split[] };
type Case = {
  id: string;
  input: string | null;
  error?: { reason: string; message: string };
  paste?: Paste;
};

const fixture = JSON.parse(readFileSync(new URL("../../tests/fixtures/paste_splits.json", import.meta.url), "utf8")) as {
  cases: Case[];
};

test("Python and TypeScript read a paste the same way", () => {
  for (const item of fixture.cases) {
    try {
      const got = readPaste(item.input);
      assert.equal(item.error, undefined, item.id);
      assert.deepEqual(got, item.paste, item.id);
    } catch (caught) {
      assert.ok(caught instanceof TimeParseError, item.id);
      assert.deepEqual({ reason: caught.reason, message: caught.message }, item.error, item.id);
    }
  }
});

test("a paste is not saved until the chips are confirmed", () => {
  const splits = [
    { text: "71.2", seconds: "71.2", reason: PASTE_SPLIT },
    { text: "72.0", seconds: "72", reason: PASTE_SPLIT },
  ];
  assert.deepEqual(confirmedPasteValues(false, splits, 6), { ok: false, reason: PASTE_UNCONFIRMED, message: "" });
  assert.deepEqual(confirmedPasteValues(true, splits, 6), {
    ok: true,
    values: ["71.2", "72", "", "", "", ""],
  });
  const tooMany = placePaste(splits, 1);
  assert.equal(tooMany.ok, false);
  if (!tooMany.ok) {
    assert.equal(tooMany.reason, PASTE_TOO_MANY);
    assert.equal(tooMany.message, "This workout has 1 rep.");
  }
  assert.equal(pasteCountMessage(6), "This workout has 6 reps.");
  const none = placePaste([], 6);
  assert.equal(none.ok, false);
  if (!none.ok) assert.equal(none.reason, PASTE_EMPTY);
  const empty = readPastedSplits("warmup");
  assert.equal(empty.ok, true);
  if (empty.ok) assert.equal(empty.reason, PASTE_EMPTY);
  const bad = readPastedSplits("1:75");
  assert.deepEqual(bad, { ok: false, reason: "time_seconds_invalid", message: "That is not a time." });
  const missing = readPastedSplits(null);
  assert.equal(missing.ok, false);
  if (!missing.ok) assert.equal(missing.reason, PASTE_NOT_TEXT);
  assert.equal(PASTE_SPLITS, "paste_splits");
  assert.equal(PASTE_EMPTY_NOTE, "No splits in that paste.");
  assert.equal(pasteStatusNote(null, null), "");
  assert.equal(pasteStatusNote(readPastedSplits("warmup"), null), PASTE_EMPTY_NOTE);
  assert.equal(pasteStatusNote(readPastedSplits("1:75"), null), "That is not a time.");
  assert.equal(PASTE_LABEL, "Paste splits");
  assert.equal(PASTE_HINT, "Paste the rep times. Nothing is saved until you confirm.");
  assert.equal(PASTE_CONFIRM, "Confirm splits");
  assert.equal(PASTE_CHIPS_LABEL, "Pasted splits");
});

test("the session form confirms pasted splits before it saves", () => {
  const view = readFileSync(new URL("../components/SessionView.tsx", import.meta.url), "utf8");
  assert.match(view, /confirmedPasteValues\(true,/);
  assert.match(view, /onPaste=/);
  assert.match(view, /PASTE_CONFIRM/);
  assert.equal(view.includes("score"), false);
  assert.equal(view.includes("readiness"), false);
  assert.equal(view.includes("probability"), false);
});
