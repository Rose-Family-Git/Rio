/** One clock reader for an 800 and a leading rep prefix. Rules only.

The twin of engines/time_parse.py. A clock is the text that was written.
`1:75` is not a time. An 800 outside the pace file's range is one sentence.
A leading `3 × 800` is reps and meters. It is never a time.
`readPaste` is the twin of `read_paste`. A pasted list keeps the text
that was written. tests/fixtures/paste_splits.json locks that reading.

No model. No score, probability, or readiness. This is not a classification,
so it does not store an ontology version. The bounds are rio/v0.3/pace.yml
`plausible_800_s`. tests/fixtures/time_parse.json locks them to this file.
*/

export const TIME_CLOCK = "time_clock";
export const TIME_NOT_A_CLOCK = "time_not_a_clock";
export const TIME_SECONDS_INVALID = "time_seconds_invalid";
export const TIME_800_OUT_OF_RANGE = "time_800_out_of_range";
export const TIME_READ_AS_STRUCTURE = "time_read_as_structure";
export const PASTE_SPLITS = "paste_splits";
export const PASTE_EMPTY = "paste_empty";
export const PASTE_NOT_TEXT = "paste_not_text";
export const PASTE_SPLIT = "paste_split";

/** 1:30 through 4:10, inclusive. The pace file is the source of these numbers. */
export const PLAUSIBLE_800_MIN = 90;
export const PLAUSIBLE_800_MAX = 250;

/** A bare integer after × is meters once it is at least this long. */
const STRUCTURE_METERS = 100;

const CLOCK = /^(\d+):(\d{2})(\.\d+)?$/;
const CLOCK_FIND = /(\d+:\d{2}(?:\.\d+)?)/g;
const STRUCTURE = /^([1-9]\d*)\s*[×x]\s*(\d+)(?![\d.])(?:\s*(meters|meter|m)\b)?/iu;

/** The sentence Start already shows when the field is not an 800 clock. */
export const START_TIME_HINT = "Enter a time like 2:02.00.";

export class TimeParseError extends Error {
  readonly reason: string;

  constructor(message: string, reason: string) {
    super(message);
    this.name = "TimeParseError";
    this.reason = reason;
  }
}

export type ClockReading = {
  text: string;
  minutes: number;
  seconds: number;
  fraction: string;
  total: string;
  reason: typeof TIME_CLOCK;
};

export type StructureReading = {
  text: string;
  count: number;
  meters: number;
  reason: typeof TIME_READ_AS_STRUCTURE;
};

export type LineReading = {
  text: string;
  reason: string;
  structure: StructureReading | null;
  clocks: ClockReading[];
};

export type PasteSplit = {
  text: string;
  seconds: string;
  reason: typeof PASTE_SPLIT;
};

export type PasteReading = {
  text: string;
  reason: typeof PASTE_SPLITS | typeof PASTE_EMPTY;
  splits: PasteSplit[];
};

export function plainRangeMessage(): string {
  return `An 800 is between ${boundLabel(PLAUSIBLE_800_MIN)} and ${boundLabel(PLAUSIBLE_800_MAX)}.`;
}

/** One clock. `1:75` throws. The text is the string that was read. */
export function readClock(value: unknown): ClockReading {
  if (typeof value !== "string") {
    throw new TimeParseError("That is not a time.", TIME_NOT_A_CLOCK);
  }
  const text = value.trim();
  const match = CLOCK.exec(text);
  if (!match) throw new TimeParseError("That is not a time.", TIME_NOT_A_CLOCK);
  const minutes = match[1] ?? "";
  const seconds = Number(match[2]);
  if (seconds >= 60) throw new TimeParseError("That is not a time.", TIME_SECONDS_INVALID);
  const fraction = match[3] ?? "";
  const total = clockTotal(minutes, seconds, fraction);
  if (compareDecimal(total, "0") <= 0) {
    throw new TimeParseError("That is not a time.", TIME_NOT_A_CLOCK);
  }
  return {
    text,
    minutes: Number(minutes),
    seconds,
    fraction,
    total,
    reason: TIME_CLOCK,
  };
}

/** An 800 for Start. A clock that is not an 800 uses `invalidMessage`. */
export function require800(value: unknown, invalidMessage: string): ClockReading {
  let reading: ClockReading;
  try {
    reading = readClock(value);
  } catch (caught) {
    if (caught instanceof TimeParseError) {
      throw new TimeParseError(invalidMessage, caught.reason);
    }
    throw caught;
  }
  if (!plausible(reading.total)) {
    throw new TimeParseError(plainRangeMessage(), TIME_800_OUT_OF_RANGE);
  }
  return reading;
}

/** A leading `3 × 800`, and the rest of the line. Otherwise the line. */
export function leadingStructure(text: string): { structure: StructureReading | null; rest: string } {
  if (!text) return { structure: null, rest: text };
  const match = STRUCTURE.exec(text);
  if (!match) return { structure: null, rest: text };
  const meters = Number(match[2]);
  const unit = match[3];
  if (meters < STRUCTURE_METERS && !unit) return { structure: null, rest: text };
  if (meters <= 0) return { structure: null, rest: text };
  const prefix = text.slice(0, match[0].length);
  return {
    structure: {
      text: prefix,
      count: Number(match[1]),
      meters,
      reason: TIME_READ_AS_STRUCTURE,
    },
    rest: text.slice(match[0].length),
  };
}

/** A clock, or a structure prefix plus any clocks after it. */
export function parseLine(value: unknown): LineReading {
  if (typeof value !== "string") {
    throw new TimeParseError("That is not a time.", TIME_NOT_A_CLOCK);
  }
  const text = value.trim();
  if (!text) throw new TimeParseError("That is not a time.", TIME_NOT_A_CLOCK);
  const found = leadingStructure(text);
  if (found.structure) {
    return {
      text,
      reason: TIME_READ_AS_STRUCTURE,
      structure: found.structure,
      clocks: clocksIn(found.rest),
    };
  }
  const clock = readClock(text);
  return { text: clock.text, reason: clock.reason, structure: null, clocks: [clock] };
}

/** The 800 Start will store, or the sentence the form shows. */
export function readStartTime(
  value: string,
  field: "current_time" | "goal_time",
): { text: string } | { error: string } {
  try {
    return { text: require800(value, `${field} is not an 800 time`).text };
  } catch (caught) {
    if (!(caught instanceof TimeParseError)) throw caught;
    if (caught.reason === TIME_800_OUT_OF_RANGE) return { error: caught.message };
    return { error: START_TIME_HINT };
  }
}

function clocksIn(rest: string): ClockReading[] {
  const clocks: ClockReading[] = [];
  for (const match of rest.matchAll(CLOCK_FIND)) {
    const token = match[1];
    const index = match.index ?? 0;
    if (!token) continue;
    const before = index > 0 ? rest.charAt(index - 1) : "";
    const after = rest.charAt(index + token.length);
    if (before && /[\d:]/.test(before)) continue;
    if (after && /[\d:]/.test(after)) continue;
    clocks.push(readClock(token));
  }
  return clocks;
}

function clockTotal(minutes: string, seconds: number, fraction: string): string {
  const whole = BigInt(minutes) * BigInt(60) + BigInt(seconds);
  if (!fraction) return whole.toString();
  return `${whole.toString()}${fraction}`;
}

function plausible(total: string): boolean {
  return compareDecimal(total, String(PLAUSIBLE_800_MIN)) >= 0 && compareDecimal(total, String(PLAUSIBLE_800_MAX)) <= 0;
}

function boundLabel(total: number): string {
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

const NUMBER_FIND = /(?<![\d:.])(\d+(?:\.\d+)?)(?![\d:.])/g;
const COUNT_MARK = /(?<![\d.])([1-9]\d*)\s*[×x]/giu;
const LABEL_INDEX = /(?:\b(?:lap|laps|rep|reps|split|splits)\s+|#\s*)(\d+)(?![\d.])/giu;
const DISTANCE_FIND = /(?<![\d:.])(\d+(?:\.\d+)?)\s*(?:kilometers|kilometer|km|meters|meter|m)\b/giu;

/** Splits in a pasted list. The twin of engines/time_parse.py `read_paste`. */
export function readPaste(value: unknown): PasteReading {
  if (typeof value !== "string") {
    throw new TimeParseError("That is not a list of splits.", PASTE_NOT_TEXT);
  }
  const text = value.trim();
  if (!text) return { text: "", reason: PASTE_EMPTY, splits: [] };
  const clocks = pasteClocks(text);
  const masked = pasteMasks(text);
  const found: { start: number; split: PasteSplit }[] = [];
  for (const item of pasteNumbers(text)) {
    if (overlaps(item.start, item.end, masked) || overlaps(item.start, item.end, clocks)) continue;
    if (!positiveSeconds(item.token)) continue;
    if (lapIndex(text, item.start, item.end, item.token, clocks)) continue;
    found.push({ start: item.start, split: { text: item.token, seconds: normalizeSeconds(item.token), reason: PASTE_SPLIT } });
  }
  for (const clock of clocks) {
    if (overlaps(clock.start, clock.end, masked)) continue;
    const reading = readClock(clock.token);
    found.push({
      start: clock.start,
      split: { text: clock.token, seconds: normalizeSeconds(reading.total), reason: PASTE_SPLIT },
    });
  }
  found.sort((left, right) => left.start - right.start);
  const splits = found.map((item) => item.split);
  return { text, reason: splits.length ? PASTE_SPLITS : PASTE_EMPTY, splits };
}

type Span = { start: number; end: number };
type ClockSpan = Span & { token: string };
type NumberSpan = Span & { token: string };

function pasteClocks(text: string): ClockSpan[] {
  const found: ClockSpan[] = [];
  for (const match of allMatches(text, CLOCK_FIND)) {
    const token = match[1];
    const index = match.index ?? 0;
    if (!token) continue;
    const before = index > 0 ? text.charAt(index - 1) : "";
    const after = text.charAt(index + token.length);
    if (before && /[\d:]/.test(before)) continue;
    if (after && /[\d:]/.test(after)) continue;
    readClock(token);
    found.push({ start: index, end: index + token.length, token });
  }
  return found;
}

function pasteNumbers(text: string): NumberSpan[] {
  const found: NumberSpan[] = [];
  for (const match of allMatches(text, NUMBER_FIND)) {
    const token = match[1];
    const index = match.index ?? 0;
    if (!token) continue;
    found.push({ start: index, end: index + token.length, token });
  }
  return found;
}

function pasteMasks(text: string): Span[] {
  const spans = structureSpans(text);
  for (const match of allMatches(text, COUNT_MARK)) {
    const index = match.index ?? 0;
    const span = { start: index, end: index + match[0].length };
    if (!overlaps(span.start, span.end, spans)) spans.push(span);
  }
  for (const match of allMatches(text, LABEL_INDEX)) {
    const token = match[1];
    const index = match.index ?? 0;
    if (!token) continue;
    const start = index + match[0].length - token.length;
    spans.push({ start, end: start + token.length });
  }
  for (const match of allMatches(text, DISTANCE_FIND)) {
    const token = match[1];
    const index = match.index ?? 0;
    if (!token) continue;
    spans.push({ start: index, end: index + token.length });
  }
  return spans;
}

function structureSpans(text: string): Span[] {
  const spans: Span[] = [];
  let index = 0;
  while (index < text.length) {
    if (!/[0-9]/.test(text.charAt(index))) {
      index += 1;
      continue;
    }
    const found = leadingStructure(text.slice(index));
    if (!found.structure) {
      index += 1;
      continue;
    }
    const end = index + found.structure.text.length;
    spans.push({ start: index, end });
    index = end > index ? end : index + 1;
  }
  return spans;
}

function lapIndex(text: string, start: number, end: number, token: string, clocks: ClockSpan[]): boolean {
  if (token.includes(".")) return false;
  const lineStart = start === 0 ? 0 : text.lastIndexOf("\n", start - 1) + 1;
  const lineBreak = text.indexOf("\n", end);
  const lineEnd = lineBreak < 0 ? text.length : lineBreak;
  for (const clock of clocks) {
    if (clock.start < end || clock.start >= lineEnd || clock.start < lineStart) continue;
    if (/^[\s,;]*$/.test(text.slice(end, clock.start))) return true;
  }
  return false;
}

function positiveSeconds(token: string): boolean {
  return compareDecimal(normalizeSeconds(token), "0") > 0;
}

function normalizeSeconds(token: string): string {
  if (!token.includes(".")) return BigInt(token).toString();
  const [whole, frac = ""] = token.split(".");
  const trimmed = frac.replace(/0+$/, "");
  const wholeText = BigInt(whole || "0").toString();
  if (!trimmed) return wholeText;
  return `${wholeText}.${trimmed}`;
}

function overlaps(start: number, end: number, spans: Span[]): boolean {
  return spans.some((span) => start < span.end && span.start < end);
}

function allMatches(text: string, pattern: RegExp): RegExpMatchArray[] {
  pattern.lastIndex = 0;
  const found = [...text.matchAll(pattern)];
  pattern.lastIndex = 0;
  return found;
}

/** Decimal strings, the way Python's Decimal compares them. Trailing zeros match. */
function compareDecimal(left: string, right: string): number {
  const [leftWhole, leftFrac = ""] = left.split(".");
  const [rightWhole, rightFrac = ""] = right.split(".");
  const whole = BigInt(leftWhole || "0") - BigInt(rightWhole || "0");
  if (whole !== BigInt(0)) return whole > BigInt(0) ? 1 : -1;
  const width = Math.max(leftFrac.length, rightFrac.length);
  const tail =
    BigInt((leftFrac + "0".repeat(width)).slice(0, width) || "0") -
    BigInt((rightFrac + "0".repeat(width)).slice(0, width) || "0");
  if (tail === BigInt(0)) return 0;
  return tail > BigInt(0) ? 1 : -1;
}
