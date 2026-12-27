import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  EMPTY_REVIEWS,
  FOUNDER_CHIP,
  LANDING_REVIEW_MIN,
  REPLY_LABEL,
  REVIEW_PAGE_SIZE,
  REVALIDATE_HEADER,
  REVIEW_SORTS,
  REVIEWS_LANDING_TAG,
  authorizeRevalidate,
  landingReviews,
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
  type PublicList,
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
  assert.match(page, /REVIEWS_UNAVAILABLE/);
  assert.match(page, /loaded.unavailable \? null : loaded.total/);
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

test("a reply keeps the exact label and a link stays off the card", () => {
  const card = readFileSync(new URL("../components/ReviewCard.tsx", import.meta.url), "utf8");
  const source = readFileSync(new URL("./reviews-public.ts", import.meta.url), "utf8");
  const replyAt = card.indexOf("rio-review-reply");
  assert.equal(replyAt > 0, true);
  const reply = card.slice(replyAt);
  assert.match(source, new RegExp(`FOUNDER_CHIP = "${FOUNDER_CHIP}"`));
  assert.match(source, new RegExp(`REPLY_LABEL = "${REPLY_LABEL}"`));
  assert.match(card, /rio-review-chip">\{FOUNDER_CHIP\}/);
  assert.match(reply, /\{REPLY_LABEL\}/);
  assert.equal(reply.includes("<a"), false);
  assert.equal(reply.includes("href"), false);
  const shown = visibleReview({
    username: "lane4",
    body: "The season was clear.",
    created_at: "2026-06-02T00:00:00+00:00",
    pr: "2:05",
    founder: false,
    reply: { body: "Glad the season stayed clear.", label: REPLY_LABEL },
  });
  assert.ok(shown);
  assert.equal(shown.founder, false);
  assert.equal(shown.reply?.label, REPLY_LABEL);
  assert.equal(shown.reply?.body, "Glad the season stayed clear.");
  const founder = visibleReview({
    username: "chase",
    body: "I run the same plan.",
    created_at: "2026-06-03T00:00:00+00:00",
    founder: true,
    reply: null,
  });
  assert.equal(founder?.founder, true);
  assert.equal(founder?.reply, null);
  const linked = visibleReview({
    username: "lane4",
    body: "The season was clear.",
    created_at: "2026-06-02T00:00:00+00:00",
    reply: { body: "See https://example.com/plan", label: REPLY_LABEL },
  });
  assert.equal(linked?.reply, null);
  const renamed = visibleReview({
    username: "lane4",
    body: "The season was clear.",
    created_at: "2026-06-02T00:00:00+00:00",
    reply: { body: "Glad the season stayed clear.", label: "Chase" },
  });
  assert.equal(renamed?.reply, null);
  assert.equal(visibleReview({ username: "lane4", body: "The season was clear.", founder: "yes" })?.founder, false);
});

function published(count: number): PublicList {
  return {
    closed: false,
    unavailable: false,
    reviews: Array.from({ length: count }, (_, index) => ({
      username: `lane${index + 1}`,
      body: `Review ${index + 1} about the season.`,
      createdAt: `2026-01-${String(index + 1).padStart(2, "0")}T00:00:00+00:00`,
      pr: "2:05",
      founder: false,
      reply: null,
      stars: null,
    })),
    total: count,
    page: 1,
    sort: "newest",
  };
}

test("the landing section stays hidden below 5 reviews and appears at 5", () => {
  assert.equal(LANDING_REVIEW_MIN, 5);
  assert.equal(landingReviews(published(0)), null);
  assert.equal(landingReviews(published(4)), null);
  const five = landingReviews(published(5));
  assert.ok(five);
  assert.equal(five.length, 5);
  assert.equal(five[0]?.username, "lane1");
  const more = landingReviews(published(6));
  assert.ok(more);
  assert.equal(more.length, 5);
  assert.equal(landingReviews({ closed: true }), null);
  assert.equal(landingReviews({ ...published(5), unavailable: true }), null);
  assert.equal(landingReviews({ ...published(8), reviews: [], total: 8 }), null);
  const page = readFileSync(new URL("../app/page.tsx", import.meta.url), "utf8");
  const landing = readFileSync(new URL("../components/ReviewsLanding.tsx", import.meta.url), "utf8");
  const route = readFileSync(new URL("../app/revalidate-reviews/route.ts", import.meta.url), "utf8");
  assert.ok(page.indexOf("<Splash") < page.indexOf("<ReviewsLanding"));
  assert.match(page, /Suspense fallback=\{null\}/);
  assert.equal(landing.includes("use client"), false);
  assert.match(landing, /"use cache"/);
  assert.match(landing, /landingReviews/);
  assert.match(landing, /cacheTag\(REVIEWS_LANDING_TAG\)/);
  assert.match(route, /authorizeRevalidate/);
  assert.match(route, /revalidateTag\(REVIEWS_LANDING_TAG, \{ expire: 0 \}\)/);
  assert.match(route, /revalidatePath\("\/"\)/);
  assert.match(route, /x-revalidate-secret|REVALIDATE_HEADER/);
  assert.equal(route.includes("Bearer"), false);
  for (const source of [page, landing, route]) {
    for (const word of BANNED) assert.equal(source.includes(word), false, word);
  }
  assert.equal(REVIEWS_LANDING_TAG, "reviews-landing");
  assert.equal(REVALIDATE_HEADER, "x-revalidate-secret");
});

test("the revalidate route accepts only the server secret", () => {
  assert.equal(authorizeRevalidate("test-revalidate-secret", ""), "missing");
  assert.equal(authorizeRevalidate("test-revalidate-secret", "   "), "missing");
  assert.equal(authorizeRevalidate(null, "test-revalidate-secret"), "refused");
  assert.equal(authorizeRevalidate("nope", "test-revalidate-secret"), "refused");
  assert.equal(authorizeRevalidate("test-revalidate-secret ", "test-revalidate-secret"), "ok");
  assert.equal(authorizeRevalidate("test-revalidate-secre", "test-revalidate-secret"), "refused");
  assert.equal(authorizeRevalidate("test-revalidate-secret-extra", "test-revalidate-secret"), "refused");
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
