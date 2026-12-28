import { cacheLife, cacheTag } from "next/cache";
import { connection } from "next/server";
import Link from "next/link";
import { ReviewCard } from "@/components/ReviewCard";
import {
  REVIEWS_LANDING_TAG,
  landingReviews,
  loadPublicReviews,
  reviewsEnabled,
} from "@/lib/reviews-public";
import "../app/reviews/reviews.css";
import "./homepage-landing.css";

/** The published list, cached until a removal drops the tag. */
async function cachedLandingReviews() {
  "use cache";
  cacheLife("hours");
  cacheTag(REVIEWS_LANDING_TAG);
  return loadPublicReviews("newest", 1, 4000);
}

/** Below the first screen. Nothing until 5 published reviews. */
export async function ReviewsLanding() {
  await connection();
  if (!reviewsEnabled()) return null;
  const loaded = await cachedLandingReviews();
  const rows = landingReviews(loaded);
  if (!rows) return null;
  return (
    <section className="rio-reviews-landing" aria-label="Reviews">
      <div className="rio-reviews-landing-inner rio-glass">
        <h2>Reviews</h2>
        <p className="rio-reviews-lede">One review from each runner. The 800 time is self-reported.</p>
        <div className="rio-reviews-list">
          {rows.map((review) => (
            <ReviewCard key={review.username} review={review} />
          ))}
        </div>
        <p className="rio-reviews-landing-more">
          <Link href="/reviews">All reviews</Link>
        </p>
      </div>
    </section>
  );
}
