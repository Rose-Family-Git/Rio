/** The signed-in review form. Rules stay on the server. This file picks the screen. */

import { TimeParseError, require800 } from "./time-parse.ts";

export const REVIEW_MAX = 500;
export const STAR_COUNT = 5;
export const HIDDEN_FIELD = "rio_hp_field";
export const REVIEWS_UNCONFIGURED = "Reviews can't be posted right now. Please try again later.";

export const LIVE_HEADING = "Thanks, it's live";
export const LIVE_DETAIL = "Your review is posted.";
export const HELD_HEADING = "Held";
export const HELD_DETAIL = "This review is held and is not on the public page.";
export const STAR_HINT = "Choose a star rating.";
export const TEXT_HINT = "Write a review from 1 to 500 characters.";
export const PR_HINT = "Self-reported. It does not change your Profile mark.";

export type ReviewPhase = "form" | "live" | "held";

/** "Posting as lane4". A blank handle is not a name. */
export function postingAs(username: string): string {
  const handle = username.trim();
  if (!handle) return "";
  return `Posting as ${handle}`;
}

/** 1 star, then 2 stars through 5 stars. */
export function starLabel(count: number): string {
  if (count === 1) return "1 star";
  return `${count} stars`;
}

/** The server's hidden field name, or rio_hp_field when the reply is not a name. */
export function hiddenFieldName(value: string): string {
  return /^[a-z][a-z0-9_]{0,40}$/.test(value) ? value : HIDDEN_FIELD;
}

/** A stored 1–5 rating, or null when the review has none. */
export function savedStars(value: unknown): number | null {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 1 || value > STAR_COUNT) return null;
  return value;
}

/**
 * A stored review is live only when it is published.
 * Every other stored code is a held state. No review means the form.
 */
export function reviewPhase(reasonCode: string | null | undefined, hasReview: boolean): ReviewPhase {
  if (!hasReview) return "form";
  if (reasonCode === "published") return "live";
  return "held";
}

export function starsProblem(value: number | null): string {
  if (value == null || !Number.isInteger(value) || value < 1 || value > STAR_COUNT) return STAR_HINT;
  return "";
}

export function reviewTextProblem(value: string): string {
  const text = value.trim();
  if (!text || text.length > REVIEW_MAX) return TEXT_HINT;
  return "";
}

/** A blank 800 is allowed. A written clock uses the same 1:30–4:10 reader as the API. */
export function prProblem(value: string): string {
  const text = value.trim();
  if (!text) return "";
  try {
    require800(text, "That is not a time.");
  } catch (caught) {
    if (caught instanceof TimeParseError) return caught.message;
    return "That is not a time.";
  }
  return "";
}
