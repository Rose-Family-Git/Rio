"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, api } from "@/lib/api";
import {
  SKEW_MINIMUM,
  showDistribution,
  sourceLabel,
  starShare,
  type SkewReport,
  type SkewSource,
} from "@/lib/review-prompt";
import { ErrorText } from "./ErrorText";
import { Footer } from "./Footer";
import { Nav } from "./Nav";
import { RequireUser } from "./RequireUser";
import { useAdminOnly } from "./useAdminOnly";
import { VIS15 } from "@/lib/vis-15";
import "./vis-15.css";

const STARS = ["1", "2", "3", "4", "5"] as const;

/** Star counts by prompt source. A source under 30 draws no distribution. */
export function AdminSkewView() {
  return (
    <RequireUser>
      <SkewBody />
    </RequireUser>
  );
}

function SkewBody() {
  const allowed = useAdminOnly();
  const [report, setReport] = useState<SkewReport | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!allowed) return;
    let live = true;
    api
      .reviewSkew()
      .then((body) => {
        if (live) setReport(body);
      })
      .catch((caught) => {
        if (!live) return;
        setError(caught instanceof ApiError ? caught.message : "Review sources could not be loaded.");
      });
    return () => {
      live = false;
    };
  }, [allowed]);

  if (!allowed) {
    return (
      <div className={`page-admin ${VIS15}`}>
        <Nav />
        <main>
          <p className="rio-wait">Loading</p>
        </main>
      </div>
    );
  }

  return (
    <div className={`page-admin ${VIS15}`}>
      <Nav />
      <main>
        <header className="rio-hero">
          <h1>Review sources</h1>
          <p className="rio-range">
            Star counts by where the review came from. A distribution is shown when that source has at least{" "}
            {SKEW_MINIMUM} reviews.
          </p>
          <Link className="rio-secondary rio-queue-link" href="/admin/reviews">
            Review queue
          </Link>
        </header>
        {error ? <ErrorText>{error}</ErrorText> : null}
        {report === null && !error ? <p className="rio-wait">Loading</p> : null}
        {report
          ? report.sources.map((source) => <SourcePanel key={source.source} source={source} />)
          : null}
        <Footer page="admin" />
      </main>
    </div>
  );
}

function SourcePanel({ source }: { source: SkewSource }) {
  const draw = showDistribution(source.count, source.shown) && source.stars != null;
  return (
    <section className="rio-card rio-skew-source" aria-label={sourceLabel(source.source)}>
      <p className="rio-mark-label">{sourceLabel(source.source)}</p>
      <p className="rio-note">
        {source.count} {source.count === 1 ? "review" : "reviews"}
      </p>
      {draw && source.stars ? <StarTable stars={source.stars} total={source.count} /> : null}
      {draw ? null : <p className="rio-empty">Not enough reviews to show this distribution.</p>}
    </section>
  );
}

function StarTable({ stars, total }: { stars: Record<string, number>; total: number }) {
  return (
    <table className="rio-table rio-skew-table">
      <caption className="rio-sr">Star counts</caption>
      <thead>
        <tr>
          <th>Stars</th>
          <th>Reviews</th>
          <th>Share</th>
        </tr>
      </thead>
      <tbody>
        {STARS.map((star) => {
          const count = Number.isInteger(stars[star]) ? stars[star] : 0;
          const share = starShare(count, total);
          return (
            <tr key={star}>
              <td>{star === "1" ? "1 star" : `${star} stars`}</td>
              <td>{count}</td>
              <td>
                <span className="rio-skew-track" aria-hidden="true">
                  <span className="rio-skew-bar" style={{ width: `${share}%` }} />
                </span>
                {share}%
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
