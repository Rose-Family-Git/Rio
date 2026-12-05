import Link from "next/link";
import { Footer } from "@/components/Footer";
import { HowReviewsWork } from "@/components/HowReviewsWork";
import { JsonLd } from "@/components/JsonLd";
import { Nav } from "@/components/Nav";
import { ReviewCard } from "@/components/ReviewCard";
import { ReviewSummary } from "@/components/ReviewSummary";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import {
  EMPTY_REVIEWS,
  REVIEW_PAGE_SIZE,
  REVIEWS_PAGE_EMPTY,
  REVIEWS_UNAVAILABLE,
  loadPublicReviews,
  reviewHref,
  reviewPage,
  reviewSort,
  reviewsEnabled,
} from "@/lib/reviews-public";
import { publicJsonLd, publicMetadata } from "@/lib/public-meta";
import "./reviews.css";

export const metadata = publicMetadata("/reviews");

// The list is request data. Block so the first 20 reviews are in the first HTML.
export const instant = false;

type ReviewsQuery = { sort?: string | string[]; page?: string | string[] };

export default async function Page({ searchParams }: { searchParams: Promise<ReviewsQuery> }) {
  await connection();
  if (!reviewsEnabled()) notFound();
  const query = await searchParams;
  const sort = reviewSort(query.sort);
  const pageNumber = reviewPage(query.page);
  const loaded = await loadPublicReviews(sort, pageNumber);
  if (loaded.closed) notFound();
  const pages = Math.max(1, Math.ceil(loaded.total / REVIEW_PAGE_SIZE));
  const empty = !loaded.unavailable && loaded.total === 0;
  return (
    <div className="page-reviews">
      <JsonLd data={publicJsonLd("/reviews")} />
      <Nav />
      <main>
        <h1>Reviews</h1>
        <p className="rio-reviews-lede">One review from each runner. The 800 time is self-reported.</p>
        <HowReviewsWork />
        <ReviewSummary total={loaded.unavailable ? null : loaded.total} sort={sort} />
        {loaded.unavailable ? <p className="rio-reviews-empty">{REVIEWS_UNAVAILABLE}</p> : null}
        {empty ? <p className="rio-reviews-empty">{EMPTY_REVIEWS}</p> : null}
        {!loaded.unavailable && loaded.total > 0 && loaded.reviews.length === 0 ? (
          <p className="rio-reviews-empty">
            {REVIEWS_PAGE_EMPTY} <Link href={reviewHref(sort)}>First page</Link>
          </p>
        ) : null}
        {loaded.reviews.length > 0 ? (
          <div className="rio-reviews-list">
            {loaded.reviews.map((review) => (
              <ReviewCard key={review.username} review={review} />
            ))}
          </div>
        ) : null}
        {loaded.total > REVIEW_PAGE_SIZE ? (
          <nav className="rio-reviews-pages" aria-label="Review pages">
            {pageNumber > 1 ? <Link href={reviewHref(sort, pageNumber - 1)}>Previous</Link> : null}
            <p>
              Page {pageNumber} of {pages}
            </p>
            {pageNumber < pages ? <Link href={reviewHref(sort, pageNumber + 1)}>Next</Link> : null}
          </nav>
        ) : null}
        <Footer />
      </main>
    </div>
  );
}
