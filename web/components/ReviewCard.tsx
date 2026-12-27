import { starLabel } from "@/lib/review-form";
import { FOUNDER_CHIP, REPLY_LABEL, reviewDate, type PublicReview } from "@/lib/reviews-public";

/** One published review. The username is the public handle. The 800 is self-reported. */
export function ReviewCard({ review }: { review: PublicReview }) {
  const when = reviewDate(review.createdAt);
  return (
    <article className="rio-review-card">
      <header className="rio-review-top">
        <p className="rio-review-name">
          <span>{review.username}</span>
          {review.founder ? <span className="rio-review-chip">{FOUNDER_CHIP}</span> : null}
        </p>
        {when ? <time dateTime={review.createdAt}>{when}</time> : null}
      </header>
      {review.stars ? (
        <p className="rio-review-stars-shown" aria-label={starLabel(review.stars)}>
          {starLabel(review.stars)}
        </p>
      ) : null}
      {review.pr ? (
        <p className="rio-review-pr">
          {review.pr} <span>self-reported</span>
        </p>
      ) : null}
      <p className="rio-review-body">{review.body}</p>
      {review.reply ? (
        <div className="rio-review-reply">
          <p className="rio-review-reply-label">{REPLY_LABEL}</p>
          <p className="rio-review-reply-body">{review.reply.body}</p>
        </div>
      ) : null}
    </article>
  );
}
