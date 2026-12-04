/** Pasted splits on the session page. The reader is web/lib/time-parse.ts.

A paste shows as chips. Nothing from it is saved until the athlete confirms.
No model. No score, probability, or readiness.
*/

import { PASTE_EMPTY, TimeParseError, readPaste, type PasteSplit } from "./time-parse.ts";

export const PASTE_LABEL = "Paste splits";
export const PASTE_HINT = "Paste the rep times. Nothing is saved until you confirm.";
export const PASTE_CONFIRM = "Confirm splits";
export const PASTE_CLEAR = "Clear";
export const PASTE_EMPTY_NOTE = "No splits in that paste.";
export const PASTE_CHIPS_LABEL = "Pasted splits";
export const PASTE_UNCONFIRMED = "paste_unconfirmed";
export const PASTE_TOO_MANY = "paste_too_many";

export type PasteView =
  | { ok: true; text: string; reason: string; splits: PasteSplit[] }
  | { ok: false; reason: string; message: string };

export type PlacedPaste = { ok: true; values: string[] } | { ok: false; reason: string; message: string };

export function pasteCountMessage(count: number): string {
  if (count === 1) return "This workout has 1 rep.";
  return `This workout has ${count} reps.`;
}

/** The chips for a paste, or the sentence the form shows. */
export function readPastedSplits(value: unknown): PasteView {
  try {
    const reading = readPaste(value);
    return { ok: true, text: reading.text, reason: reading.reason, splits: reading.splits };
  } catch (caught) {
    if (!(caught instanceof TimeParseError)) throw caught;
    return { ok: false, reason: caught.reason, message: caught.message };
  }
}

/** Box values for a paste that fits this workout. */
export function placePaste(splits: readonly { seconds: string }[], count: number): PlacedPaste {
  if (!splits.length) return { ok: false, reason: PASTE_EMPTY, message: PASTE_EMPTY_NOTE };
  if (splits.length > count) return { ok: false, reason: PASTE_TOO_MANY, message: pasteCountMessage(count) };
  const values = Array.from({ length: count }, () => "");
  splits.forEach((split, index) => {
    values[index] = split.seconds;
  });
  return { ok: true, values };
}

/** The sentence under the chips. A paste that can be confirmed stays quiet. */
export function pasteStatusNote(reading: PasteView | null, placed: PlacedPaste | null): string {
  if (!reading) return "";
  if (!reading.ok) return reading.message;
  if (!reading.splits.length) return PASTE_EMPTY_NOTE;
  if (placed && !placed.ok) return placed.message;
  return "";
}

/** A paste is saved only after the athlete confirms the chips. */
export function confirmedPasteValues(
  confirmed: boolean,
  splits: readonly { seconds: string }[],
  count: number,
): PlacedPaste {
  if (!confirmed) return { ok: false, reason: PASTE_UNCONFIRMED, message: "" };
  return placePaste(splits, count);
}
