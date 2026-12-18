"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Footer } from "./Footer";
import { Nav } from "./Nav";
import { RequireUser } from "./RequireUser";
import { useAdminOnly } from "./useAdminOnly";
import { ApiError, api } from "@/lib/api";
import { ErrorText } from "./ErrorText";
import { QUEUE_REASONS, daysLeftLabel, type AdminReview, type QueueReason } from "@/lib/review-queue";
import { VIS15, reviewPublishClass } from "@/lib/vis-15";
import "./vis-15.css";

export function AdminReviewsView() {
  return (
    <RequireUser>
      <QueueBody />
    </RequireUser>
  );
}

function QueueBody() {
  const allowed = useAdminOnly();
  const [reviews, setReviews] = useState<AdminReview[] | null>(null);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!allowed) return;
    void load(setReviews, setError);
  }, [allowed]);

  async function publish(review: AdminReview, confirm: boolean) {
    setError("");
    setNote("");
    if (!confirm) {
      setError("Confirm the publish first.");
      return;
    }
    setBusy(true);
    try {
      const body = await api.publishReview(review.id, true);
      setNote(body.detail);
      await load(setReviews, setError);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "That review could not be published.");
    } finally {
      setBusy(false);
    }
  }

  async function remove(review: AdminReview, reason: QueueReason, confirm: boolean) {
    setError("");
    setNote("");
    if (!confirm) {
      setError("Confirm the delete first.");
      return;
    }
    setBusy(true);
    try {
      const body = await api.removeReview(review.id, reason, true);
      setNote(body.detail);
      await load(setReviews, setError);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "That review could not be removed.");
    } finally {
      setBusy(false);
    }
  }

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
          <h1>Review queue</h1>
          <p className="rio-range">Held reviews. Publish puts one on the public page. Remove takes a reason.</p>
          <Link className="rio-secondary rio-queue-link" href="/admin">
            Admin
          </Link>
          <Link className="rio-secondary rio-queue-link" href="/admin/reviews/skew">
            Review sources
          </Link>
        </header>
        {error ? <ErrorText>{error}</ErrorText> : null}
        {note ? <p className="rio-note">{note}</p> : null}
        {reviews === null ? <p className="rio-wait">Loading</p> : null}
        {reviews && reviews.length === 0 && !error ? <p className="rio-empty">No reviews are waiting.</p> : null}
        {reviews && reviews.length > 0
          ? reviews.map((review, index) => (
              <QueueCard
                key={review.id}
                review={review}
                busy={busy}
                publishClass={reviewPublishClass(index)}
                onPublish={publish}
                onRemove={remove}
              />
            ))
          : null}
        <Footer page="admin" />
      </main>
    </div>
  );
}

function QueueCard({
  review,
  busy,
  publishClass,
  onPublish,
  onRemove,
}: {
  review: AdminReview;
  busy: boolean;
  publishClass: "rio-primary" | "rio-secondary";
  onPublish: (review: AdminReview, confirm: boolean) => Promise<void>;
  onRemove: (review: AdminReview, reason: QueueReason, confirm: boolean) => Promise<void>;
}) {
  const [publishConfirm, setPublishConfirm] = useState(false);
  const [removeConfirm, setRemoveConfirm] = useState(false);
  const [reason, setReason] = useState<QueueReason>("fake");
  const name = review.username || "No username";

  return (
    <article className="rio-queue-card">
      <p className="rio-mark-label">{name}</p>
      <p className="rio-note">
        {daysLeftLabel(review.days_left)} · {review.reason_code}
        {review.pr ? ` · ${review.pr} self-reported` : ""}
      </p>
      <p>{review.body}</p>
      <label className="rio-check">
        <input type="checkbox" checked={publishConfirm} onChange={(event) => setPublishConfirm(event.target.checked)} />
        Publish this review
      </label>
      <button type="button" className={publishClass} disabled={busy} onClick={() => void onPublish(review, publishConfirm)}>
        Publish
      </button>
      <label>
        Reason
        <select
          value={reason}
          onChange={(event) => setReason(event.target.value as QueueReason)}
          aria-label={`Reason for ${name}`}
        >
          {QUEUE_REASONS.map((item) => (
            <option key={item.id} value={item.id}>
              {item.label}
            </option>
          ))}
        </select>
      </label>
      <label className="rio-check">
        <input type="checkbox" checked={removeConfirm} onChange={(event) => setRemoveConfirm(event.target.checked)} />
        Remove this review
      </label>
      <button type="button" className="rio-secondary" disabled={busy} onClick={() => void onRemove(review, reason, removeConfirm)}>
        Remove
      </button>
    </article>
  );
}

async function load(
  setReviews: (reviews: AdminReview[]) => void,
  setError: (message: string) => void,
) {
  try {
    const listed = await api.adminReviews();
    setReviews(listed.reviews);
  } catch (caught) {
    setError(caught instanceof ApiError ? caught.message : "That page is for the admin account.");
    setReviews([]);
  }
}
