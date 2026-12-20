"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiBase } from "@/lib/api";
import { useReviewsEnabled } from "@/lib/reviews-flag";
import { LANDING_REVIEW_MIN } from "@/lib/reviews-public";

/** Public /reviews stays out of the nav until 5 published reviews exist. */
export function PublicReviewsLink() {
  const reviewsOn = useReviewsEnabled();
  const [show, setShow] = useState(false);

  useEffect(() => {
    if (!reviewsOn) return;
    let live = true;
    void fetch(`${apiBase()}/reviews?sort=newest&page=1`, {
      headers: { Accept: "application/json" },
      cache: "no-store",
    })
      .then(async (response) => {
        if (!live) return;
        if (!response.ok) {
          setShow(false);
          return;
        }
        const body = (await response.json()) as { total?: unknown };
        const total = typeof body.total === "number" ? body.total : 0;
        setShow(total >= LANDING_REVIEW_MIN);
      })
      .catch(() => {
        if (live) setShow(false);
      });
    return () => {
      live = false;
    };
  }, [reviewsOn]);

  if (!reviewsOn || !show) return null;
  return (
    <Link className="rio-web01-public-link" href="/reviews">
      Reviews
    </Link>
  );
}
