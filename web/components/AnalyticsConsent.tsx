"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  loadGtag,
  measurementId,
  readAnalyticsChoice,
  shouldLoadAnalytics,
  storeAnalyticsChoice,
  type AnalyticsChoice,
} from "@/lib/analytics";

type ChoiceState = AnalyticsChoice | null | "pending";

/** The Google tag is inserted after Accept. next/script is not used, because it can fetch before the click. */
export function AnalyticsConsent() {
  const id = measurementId();
  const [choice, setChoice] = useState<ChoiceState>("pending");

  useEffect(() => {
    if (!id) return;
    const stored = readAnalyticsChoice(window.localStorage);
    if (shouldLoadAnalytics(stored, id)) loadGtag(id);
    // This browser's stored choice is not available on the server.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setChoice(stored);
  }, [id]);

  if (!id || choice === "pending" || choice !== null) return null;

  function choose(next: AnalyticsChoice) {
    if (!storeAnalyticsChoice(window.localStorage, next)) return;
    setChoice(next);
    if (shouldLoadAnalytics(next, id)) loadGtag(id);
  }

  return (
    <section className="rio-analytics" aria-label="Analytics">
      <p>
        Count visits with Google Analytics? Nothing is sent until you accept. <Link href="/privacy">Privacy</Link>
      </p>
      <div className="rio-analytics-actions">
        <button type="button" className="rio-analytics-decline" onClick={() => choose("declined")}>
          Decline
        </button>
        <button type="button" className="rio-analytics-accept" onClick={() => choose("accepted")}>
          Accept
        </button>
      </div>
    </section>
  );
}
