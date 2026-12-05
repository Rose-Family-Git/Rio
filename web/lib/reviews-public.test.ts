import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  EMPTY_REVIEWS,
  REVIEW_PAGE_SIZE,
  REVIEW_SORTS,
  parsePublicList,
  reviewCount,
  reviewDate,
  reviewHref,
  reviewPage,
  reviewSort,
  reviewsEnabled,
  reviewsReadUrl,
  shownReviews,
  visibleReview,
} from "./reviews-public.ts";

const BANNED = ["score", "probability", "readiness"];

function review(index: number, extra: Record<string, unknown> = {}) {
  return {
    username: `lane${index}`,
    body: `Review ${index} about the season.`,
    created_at: `2026-01-${String(index).padStart(2, "0")}T00:00:00+00:00`,
    pr: "2:05",
    pr_label: "self-reported",
    ...extra,
  };
}

test("the reviews page is server rendered and stays on the public list", () => {
  const page = readFileSync(new URL("../app/reviews/page.tsx", import.meta.url), "utf8");
  const card = readFileSync(new URL("../components/ReviewCard.tsx", import.meta.url), "utf8");
  const summary = readFileSync(new URL("../components/ReviewSummary.tsx", import.meta.url), "utf8");
  const how = readFileSync(new URL("../components/HowReviewsWork.tsx", import.meta.url), "utf8");
  const copy = readFileSync(new URL("./review-privacy.ts", import.meta.url), "utf8");
  for (const source of [page, card, summary, how]) {
    assert.equal(source.includes("use client"), false, source.slice(0, 40));
    for (const word of BANNED) assert.equal(source.includes(word), false, word);
  }
  assert.match(page, /ReviewCard/);
  assert.match(page, /ReviewSummary/);
  assert.match(page, /HowReviewsWork/);
  assert.match(how, /How reviews work/);
  assert.match(how, /KEEP_REVIEW_LABEL/);
  assert.match(how, /KEEP_REVIEW_NOTE/);
  assert.match(copy, /Keep my review/);
  assert.match(copy, /self-reported 800 are removed/);
  assert.match(page, /instant = false/);
  assert.match(page, /EMPTY_REVIEWS/);
  assert.equal(REVIEW_SORTS.length >= 2, true);
  for (const item of REVIEW_SORTS) {
    assert.equal(reviewHref(item.id).startsWith("/reviews"), true);
    assert.equal(reviewHref(item.id).includes("javascript:"), false);
  }
});

test("sort links and the first 20 need no script", () => {
  assert.equal(reviewHref("newest"), "/reviews");
  assert.equal(reviewHref("oldest"), "/reviews?sort=oldest");
  assert.equal(reviewHref("fastest", 2), "/reviews?sort=fastest&page=2");
  assert.equal(reviewHref("newest", 2), "/reviews?page=2");
  assert.equal(reviewSort("oldest"), "oldest");
  assert.equal(reviewSort("score"), "newest");
  assert.equal(reviewSort(undefined), "newest");
  assert.equal(reviewPage("2"), 2);
  assert.equal(reviewPage("nope"), 1);
  assert.equal(reviewPage("0"), 1);
  assert.equal(reviewsEnabled(undefined), true);
  assert.equal(reviewsEnabled(""), true);
  assert.equal(reviewsEnabled("off"), false);
  assert.equal(reviewsEnabled("0"), false);
  assert.equal(reviewsEnabled("false"), false);
  assert.equal(reviewsEnabled("on"), true);
  assert.equal(reviewDate("2026-12-04T21:00:00+00:00"), "4 Dec 2026");
  assert.equal(reviewCount(1), "1 review");
  assert.equal(reviewCount(0), "0 reviews");
  assert.equal(EMPTY_REVIEWS.includes("score"), false);
});

test("held, removed, and nameless rows stay out of the first 20", () => {
  const rows = Array.from({ length: 21 }, (_, index) => review(index + 1));
  rows.push(review(30, { reason_code: "held_medical", body: "This review is held.", username: "held" }));
  rows.push(review(31, { username: "", body: "No handle." }));
  rows.push(review(32, { username: "mail@example.com", body: "An email handle." }));
  const visible = rows.map(visibleReview).filter((row) => row !== null);
  const shown = shownReviews(visible);
  assert.equal(shown.length, REVIEW_PAGE_SIZE);
  assert.equal(shown.length, 20);
  assert.equal(shown.some((row) => row.body === "This review is held."), false);
  assert.equal(shown.some((row) => row.body === "No handle."), false);
  assert.equal(shown.some((row) => row.username.includes("@")), false);
  assert.equal(shown.some((row) => row.body === "Review 21 about the season."), false);
  const parsed = parsePublicList({ reviews: rows, total: 21 }, "newest", 1);
  assert.ok(parsed);
  assert.equal(parsed.reviews.length, 20);
  assert.equal(parsed.closed, false);
  assert.equal(JSON.stringify(parsed).includes('"score"'), false);
  assert.equal(visibleReview(null), null);
});

test("the read url stays on the reviews path", () => {
  const previous = process.env.NEXT_PUBLIC_RIO_API_URL;
  process.env.NEXT_PUBLIC_RIO_API_URL = "http://localhost:8000";
  try {
    assert.equal(reviewsReadUrl("oldest", 2), "http://localhost:8000/reviews?sort=oldest&page=2");
  } finally {
    if (previous === undefined) delete process.env.NEXT_PUBLIC_RIO_API_URL;
    else process.env.NEXT_PUBLIC_RIO_API_URL = previous;
  }
});
