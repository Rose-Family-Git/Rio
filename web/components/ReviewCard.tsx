import { reviewDate, type PublicReview } from "@/lib/reviews-public";

/** One published review. The username is the public handle. The 800 is self-reported. */
export function ReviewCard({ review }: { review: PublicReview }) {
  const when = reviewDate(review.createdAt);
  return (
    <article className="rio-review-card">
      <header className="rio-review-top">
        <p className="rio-review-name">{review.username}</p>
        {when ? <time dateTime={review.createdAt}>{when}</time> : null}
      </header>
      {review.pr ? (
        <p className="rio-review-pr">
          {review.pr} <span>self-reported</span>
        </p>
      ) : null}
      <p className="rio-review-body">{review.body}</p>
    </article>
  );
}
