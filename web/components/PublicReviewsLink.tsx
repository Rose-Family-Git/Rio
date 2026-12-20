"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useReviewsEnabled } from "@/lib/reviews-flag";

/** Same floor as the landing reviews section. Kept here so this client link does not import the server reviews module. */
const PUBLIC_REVIEWS_NAV_MIN = 5;

function reviewsApiRoot(): string {
  const raw = process.env.NEXT_PUBLIC_RIO_API_URL || "http://localhost:8000";
  return raw.replace(/\/$/, "");
}

/** Public /reviews stays out of the nav until 5 published reviews exist. */
export function PublicReviewsLink() {
  const reviewsOn = useReviewsEnabled();
  const [show, setShow] = useState(false);

  useEffect(() => {
    if (!reviewsOn) return;
    let live = true;
    void fetch(`${reviewsApiRoot()}/reviews?sort=newest&page=1`, {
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
        setShow(total >= PUBLIC_REVIEWS_NAV_MIN);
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
