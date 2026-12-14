/** Post-race result. The time route and the race-adjustment route stay the rules.

No splits saves the final time on POST /seasons/current/race-time.
Four cumulative splits save the time on POST /seasons/current/race-adjustment.
Keep my plan is that route's keep value, and only when the response offers it.
Nothing here writes a mark, a score, a probability, or a readiness value.
*/

import { TimeParseError, readPaste } from "./time-parse.ts";

export const RACE_VS_PLAN = "Your race vs plan";
export const SPLITS_HINT = "Optional. Cumulative times, like 27.5, 58.0, 1:29.0, 2:01.4.";
export const SPLITS_PARTIAL = "Enter all four splits, or leave them blank.";
export const SPLITS_CLOCK = "Enter a split like 27.5 or 1:29.0.";
export const SPLITS_ORDER = "Each split is later than the one before it.";
export const KEEP_MY_PLAN = "Keep my plan";
export const SWAP_CODE = "race_adjust_swapped";
export const SWAP_WHY = "This session was swapped after the race.";

export const SPLIT_MARKS = [200, 400, 600, 800] as const;

/** Shown when the response has a reason and no split clocks. Facts, not grades. */
export const GAP_BY_REASON: Record<string, string> = {
  race_adjust_swapped: "Your splits were slower than the plan, so a later session changed.",
  race_adjust_held: "Your splits stayed with the plan, so the next weeks stay.",
  race_adjust_time_only: "The time is saved. No splits were compared, so the next weeks stay.",
  race_adjust_bound: "This race was already compared, so the next weeks stay.",
  race_adjust_kept: "The plan is back to what it was before the swap.",
};

export type RaceAdjustWrite =
  | { date: string; time: string; splits: string[] }
  | { keep: typeof KEEP_MY_PLAN };

export function readRaceSplits(values: readonly string[]): { splits: string[] | null } | { error: string } {
  const trimmed = values.map((value) => value.trim());
  if (trimmed.every((value) => value === "")) return { splits: null };
  if (trimmed.some((value) => value === "")) return { error: SPLITS_PARTIAL };
  const clocks: { text: string; seconds: string }[] = [];
  for (const value of trimmed) {
    let reading;
    try {
      reading = readPaste(value);
    } catch (caught) {
      if (caught instanceof TimeParseError) return { error: SPLITS_CLOCK };
      throw caught;
    }
    if (reading.splits.length !== 1) return { error: SPLITS_CLOCK };
    const split = reading.splits[0];
    if (!split) return { error: SPLITS_CLOCK };
    clocks.push({ text: split.text, seconds: split.seconds });
  }
  for (let index = 1; index < clocks.length; index += 1) {
    const previous = clocks[index - 1];
    const current = clocks[index];
    if (!previous || !current || compareSeconds(previous.seconds, current.seconds) >= 0) {
      return { error: SPLITS_ORDER };
    }
  }
  return { splits: clocks.map((clock) => clock.text) };
}

export function raceAdjustBody(date: string, time: string, splits: readonly string[]): { date: string; time: string; splits: string[] } {
  return { date, time, splits: [...splits] };
}

export function keepBody(): { keep: typeof KEEP_MY_PLAN } {
  return { keep: KEEP_MY_PLAN };
}

/** The gap line the race-adjustment response can show. Clocks win over the reason sentence. */
export function gapLineFromAdjustment(body: unknown): string {
  if (!body || typeof body !== "object") return "";
  const row = body as Record<string, unknown>;
  const clocks = formatGaps(row.gaps);
  if (clocks) return clocks;
  if (typeof row.gap_line === "string" && row.gap_line.trim()) return row.gap_line.trim();
  const code = typeof row.reason_code === "string" ? row.reason_code : "";
  return GAP_BY_REASON[code] || "";
}

/** Keep my plan is offered only when the response says so. */
export function keepOffered(body: unknown): boolean {
  if (!body || typeof body !== "object") return false;
  return (body as Record<string, unknown>).keep === KEEP_MY_PLAN;
}

export function swapWhyLine(codes: readonly string[] | null | undefined): string {
  if (!codes || !codes.includes(SWAP_CODE)) return "";
  return SWAP_WHY;
}

function formatGaps(value: unknown): string {
  if (!Array.isArray(value) || value.length === 0) return "";
  const parts: string[] = [];
  for (const item of value) {
    if (!item || typeof item !== "object") return "";
    const row = item as Record<string, unknown>;
    const meters = row.meters;
    const typed = typeof row.typed_clock === "string" ? row.typed_clock.trim() : "";
    const model = typeof row.model_clock === "string" ? row.model_clock.trim() : "";
    if (typeof meters !== "number" || !Number.isInteger(meters) || !typed || !model) return "";
    parts.push(`${meters} m ${typed} versus plan ${model}`);
  }
  return `${parts.join(". ")}.`;
}

function compareSeconds(left: string, right: string): number {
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
