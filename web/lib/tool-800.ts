/**
 * Free /tools/800 table. The splits are the N41 race model
 * (0.229 / 0.483 / 0.742, then the finish), rounded to a tenth, half up,
 * the same way engines/pace.py race_splits rounds. The 400 and the 600
 * are also a rough range, one second either side of that split.
 * This module does not fetch, and it does not store a score.
 */

export const TOOL_800_PATH = "/tools/800";

/** Cumulative shares of the 800 at 200, 400, and 600, in thousandths. */
export const RACE_SPLIT_MILLI = [229, 483, 742] as const;

export const SPLIT_REASON = "pace_race_split_goal";
export const RANGE_REASON = "tool_800_rough_range";
export const TOOL_ONTOLOGY = "rio/v0.3";

/** One second either side. The label on the 400 and the 600. */
export const ROUGH_RANGE_SECONDS = 1;

/** The pace file's plausible 800, 1:30.0 through 4:10.0. */
export const TOOL_800_MIN_S = 90;
export const TOOL_800_MAX_S = 250;

const BANNED = new Set(["score", "probability", "readiness", "readiness_score"]);

export type Tool800Row = {
  seconds: number;
  clock: string;
  splits: readonly [string, string, string, string];
  line: string;
  call: string;
  rough400: string;
  rough600: string;
  reasonCodes: readonly [typeof SPLIT_REASON, typeof RANGE_REASON];
  ontologyVersion: typeof TOOL_ONTOLOGY;
};

/** Tenths of a second. `milli` is the share in thousandths. Half up. */
export function splitTenths(seconds: number, milli: number): number {
  if (!Number.isInteger(seconds) || seconds <= 0) throw new Error("800 seconds are not a whole mark");
  return splitTenthsFromRace(seconds * 10, milli);
}

/** Race time in tenths. `milli` is the share in thousandths. Half up. */
export function splitTenthsFromRace(raceTenths: number, milli: number): number {
  if (!Number.isInteger(raceTenths) || raceTenths <= 0) throw new Error("800 tenths are not a mark");
  if (!Number.isInteger(milli) || milli <= 0) throw new Error("split share is not a thousandth");
  return Math.floor((raceTenths * milli + 500) / 1000);
}

/** A tenth under a minute. From a minute up, m:ss.t. */
export function splitClock(tenths: number): string {
  if (!Number.isInteger(tenths) || tenths < 0) throw new Error("split tenths are not a clock");
  if (tenths < 600) return plainTenths(tenths);
  const minutes = Math.floor(tenths / 600);
  const remain = tenths - minutes * 600;
  const sec = Math.floor(remain / 10);
  const frac = remain % 10;
  return `${minutes}:${String(sec).padStart(2, "0")}.${frac}`;
}

/** The go-out call keeps a plain tenth, including past a minute. */
export function plainTenths(tenths: number): string {
  const units = Math.floor(tenths / 10);
  const frac = tenths % 10;
  return `${units}.${frac}`;
}

export function roughRange(tenths: number): string {
  const width = ROUGH_RANGE_SECONDS * 10;
  return `${splitClock(tenths - width)} to ${splitClock(tenths + width)}`;
}

export function isTool800Path(pathname: string): boolean {
  const path = pathname.length > 1 && pathname.endsWith("/") ? pathname.slice(0, -1) : pathname || "/";
  return path === TOOL_800_PATH;
}

const CLOCK = /^(\d+):([0-5]\d)(?:\.(\d))?$/;

/** Parse `2:02.9` or `2:02` into tenths. Null when the text is not an 800 clock. */
export function parseTool800Clock(value: string): number | null {
  const match = CLOCK.exec(value.trim());
  if (!match) return null;
  const tenths = Number(match[1]) * 600 + Number(match[2]) * 10 + Number(match[3] ?? "0");
  if (tenths < TOOL_800_MIN_S * 10 || tenths > TOOL_800_MAX_S * 10) return null;
  return tenths;
}

export function tool800RowFromTenths(raceTenths: number): Tool800Row {
  if (!Number.isInteger(raceTenths) || raceTenths < TOOL_800_MIN_S * 10 || raceTenths > TOOL_800_MAX_S * 10) {
    throw new Error("800 seconds are outside 1:30.0 through 4:10.0");
  }
  const marks = RACE_SPLIT_MILLI.map((milli) => splitTenthsFromRace(raceTenths, milli));
  const finish = raceTenths;
  const tenths = [...marks, finish];
  if (tenths.some((item, index) => index > 0 && item <= tenths[index - 1]!)) {
    throw new Error("race splits are not in order");
  }
  const splits = tenths.map(splitClock) as [string, string, string, string];
  const goOut = marks[1]!;
  const close = finish - goOut;
  const row: Tool800Row = {
    seconds: raceTenths / 10,
    clock: splitClock(finish),
    splits,
    line: splits.join(" / "),
    call: `Go out in ${plainTenths(goOut)}, close in ${plainTenths(close)}.`,
    rough400: roughRange(goOut),
    rough600: roughRange(marks[2]!),
    reasonCodes: [SPLIT_REASON, RANGE_REASON],
    ontologyVersion: TOOL_ONTOLOGY,
  };
  for (const key of Object.keys(row)) {
    if (BANNED.has(key)) throw new Error(`${key} is not an 800 tool field`);
  }
  return row;
}

export function tool800Row(seconds: number): Tool800Row {
  if (!Number.isInteger(seconds) || seconds < TOOL_800_MIN_S || seconds > TOOL_800_MAX_S) {
    throw new Error("800 seconds are outside 1:30.0 through 4:10.0");
  }
  return tool800RowFromTenths(seconds * 10);
}

export function tool800Rows(): Tool800Row[] {
  const rows: Tool800Row[] = [];
  for (let seconds = TOOL_800_MIN_S; seconds <= TOOL_800_MAX_S; seconds += 1) {
    rows.push(tool800Row(seconds));
  }
  return rows;
}
