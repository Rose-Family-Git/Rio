import Link from "next/link";
import { REVIEW_SORTS, reviewCount, reviewHref, type ReviewSort } from "@/lib/reviews-public";

/** The count and the sort links. Each sort is a normal link. */
export function ReviewSummary({ total, sort }: { total: number | null; sort: ReviewSort }) {
  return (
    <div className="rio-reviews-summary">
      {total === null ? null : <p className="rio-reviews-count">{reviewCount(total)}</p>}
      {total === 0 ? null : (
        <nav aria-label="Sort reviews">
          {REVIEW_SORTS.map((item) => (
            <Link key={item.id} href={reviewHref(item.id)} aria-current={item.id === sort ? "page" : undefined}>
              {item.label}
            </Link>
          ))}
        </nav>
      )}
    </div>
  );
}
