"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { promptCopy, reviewHref, type PromptSource } from "@/lib/review-prompt";

/**
 * The ask after a finished block, at season end, or from the standing link.
 * The words are promptCopy(). They do not take a session result.
 */
export function ReviewPrompt({
  source,
  standing,
  onPage = false,
  onOptOut,
}: {
  source: PromptSource;
  standing: boolean;
  onPage?: boolean;
  onOptOut: () => void;
}) {
  const copy = promptCopy();
  const [busy, setBusy] = useState(false);
  const [hidden, setHidden] = useState(false);

  useEffect(() => {
    let live = true;
    void api
      .reviewPromptShown(standing)
      .then((body) => {
        if (!live) return;
        if (body.reason_code !== "prompt_shown") setHidden(true);
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [standing]);

  if (hidden) return null;

  async function optOut() {
    setBusy(true);
    try {
      const body = await api.reviewPromptOptOut();
      if (body.reason_code !== "prompt_opted_out") {
        setBusy(false);
        return;
      }
      onOptOut();
      setHidden(true);
    } catch {
      setBusy(false);
    }
  }

  return (
    <section className="rio-soft-card rio-review-prompt" aria-label={copy.heading}>
      <h2>{copy.heading}</h2>
      <p>{copy.detail}</p>
      {onPage ? (
        <button
          type="button"
          className="rio-primary"
          onClick={() => document.getElementById("review-stars")?.focus()}
        >
          {copy.write}
        </button>
      ) : (
        <Link className="rio-primary" href={reviewHref(source)}>
          {copy.write}
        </Link>
      )}
      <button type="button" className="rio-secondary" disabled={busy} onClick={() => void optOut()}>
        {copy.dismiss}
      </button>
    </section>
  );
}
