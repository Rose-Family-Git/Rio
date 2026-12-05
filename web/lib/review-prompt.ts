/** The review prompt card. The words do not change with a session. */

export const SKEW_MINIMUM = 30;

export const PROMPT_SOURCES = ["block", "season_end", "standing_link"] as const;

export type PromptSource = (typeof PROMPT_SOURCES)[number];

export const STANDING_REVIEW_HREF = "/review?source=standing_link";

export const PROMPT_HEADING = "Review Rio";
export const PROMPT_DETAIL = "A short review helps other runners. It is optional.";
export const PROMPT_WRITE = "Write a review";
export const PROMPT_DISMISS = "Don't ask again";

export type PromptCopy = {
  heading: string;
  detail: string;
  write: string;
  dismiss: string;
};

export type PromptReply = {
  ask: boolean;
  reason_code: string;
  source: string;
  detail: string;
};

export type SkewStars = Record<string, number>;

export type SkewSource = {
  source: string;
  count: number;
  shown: boolean;
  stars?: SkewStars;
};

export type SkewReport = {
  sources: SkewSource[];
  minimum: number;
  reason_code: string;
};

export const SOURCE_LABELS: Record<PromptSource, string> = {
  block: "After a block",
  season_end: "Season end",
  standing_link: "Standing link",
};

/** The card says the same thing every time. A session result is not an input. */
export function promptCopy(): PromptCopy {
  return {
    heading: PROMPT_HEADING,
    detail: PROMPT_DETAIL,
    write: PROMPT_WRITE,
    dismiss: PROMPT_DISMISS,
  };
}

export function isPromptSource(value: string): value is PromptSource {
  return (PROMPT_SOURCES as readonly string[]).includes(value);
}

export function reviewHref(source: PromptSource): string {
  return `/review?source=${source}`;
}

/** The source to store with a review. Anything else is left off the row. */
export function filedSource(value: string): PromptSource | "" {
  return isPromptSource(value) ? value : "";
}

/**
 * A block or season-end visit keeps that occasion.
 * Every other opening of the review page is the standing link.
 */
export function promptStanding(value: string): boolean {
  const source = filedSource(value);
  return source !== "block" && source !== "season_end";
}

/** Bars only when the server showed the source and the count is at least 30. */
export function showDistribution(count: number, shown: boolean): boolean {
  return shown === true && Number.isInteger(count) && count >= SKEW_MINIMUM;
}

export function sourceLabel(source: string): string {
  return isPromptSource(source) ? SOURCE_LABELS[source] : "Source";
}

export function starShare(count: number, total: number): number {
  if (!Number.isInteger(count) || count < 0 || !Number.isInteger(total) || total < SKEW_MINIMUM) return 0;
  return Math.round((count / total) * 100);
}
