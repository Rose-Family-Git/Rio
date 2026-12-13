import Link from "next/link";
import { KEEP_REVIEW_LABEL, KEEP_REVIEW_NOTE } from "@/lib/review-privacy";

/** How a public review is posted, shown, and removed. Rules only. */
export function HowReviewsWork() {
  return (
    <section className="rio-reviews-how" aria-labelledby="how-reviews-work">
      <h2 id="how-reviews-work">How reviews work</h2>
      <ul>
        <li>One review per account. You post it while signed in.</li>
        <li>This page shows your username, the review, and an optional 800 labeled self-reported.</li>
        <li>That 800 is not a pace mark and does not change the time on Profile.</li>
        <li>Your name, your email, and your account are not shown.</li>
        <li>A review with a link, an email address, or a phone number is not posted.</li>
        <li>You can delete the review and keep the account.</li>
        <li>
          Delete my account removes the review. {KEEP_REVIEW_LABEL} is off unless you check it. {KEEP_REVIEW_NOTE}
        </li>
      </ul>
      <p>
        <Link href="/privacy#reviews">Privacy policy</Link>
      </p>
    </section>
  );
}
