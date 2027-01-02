"use client";

import { useEffect, useState } from "react";
import { useAuth } from "@/lib/auth";
import { intervalsPoll } from "@/lib/intervals-client";
import {
  type HomeIntervalsCard,
  errorAction,
  homeIntervalsCard,
  intervalsAuthorize,
  readNotNow,
  rememberNotNow,
  tryAgainLabel,
} from "@/lib/intervals-errors";
import { ErrorText } from "./ErrorText";
import "./intervals-home.css";

/** Home's Intervals card. Buttons stay secondary so Home keeps one primary. */
export function IntervalsHomeCard({ accountId }: { accountId: string }) {
  const [view, setView] = useState<HomeIntervalsCard>({ show: false });
  const [clickError, setClickError] = useState("");
  const [wait, setWait] = useState(0);
  const [busy, setBusy] = useState(false);
  const [hidden, setHidden] = useState(false);
  const { athlete } = useAuth();

  useEffect(() => {
    if (wait <= 0) return;
    const id = window.setTimeout(() => setWait((left) => (left > 0 ? left - 1 : 0)), 1000);
    return () => window.clearTimeout(id);
  }, [wait]);

  useEffect(() => {
    if (athlete?.intervals_configured === false) return;
    let live = true;
    void intervalsPoll().then((result) => {
      if (!live) return;
      const dismissed = readNotNow(window.localStorage, accountId, Date.now());
      const next = homeIntervalsCard(result.status, result.body, dismissed);
      setView(next);
      if (next.show && next.wait > 0) setWait(next.wait);
    });
    return () => {
      live = false;
    };
  }, [accountId, athlete?.intervals_configured]);

  if (!view.show || hidden) return null;
  const card = view;
  const label = wait > 0 ? tryAgainLabel(wait) || card.button : card.button;
  const shownError = clickError || card.error;

  async function go() {
    if (card.mode === "strava" || busy || wait > 0) return;
    setBusy(true);
    setClickError("");
    const result = await intervalsAuthorize(card.mode === "reconnect" ? "reconnect" : "connect");
    if (result.ok) {
      window.location.assign(result.url);
      return;
    }
    if (errorAction(result.error) === "hide") {
      setHidden(true);
      return;
    }
    setClickError(result.error);
    setWait(result.wait);
    setBusy(false);
  }

  function dismiss() {
    rememberNotNow(window.localStorage, accountId, Date.now());
    setHidden(true);
  }

  return (
    <section className="rio-soft-card rio-intervals-offer" aria-label="Intervals.icu">
      {card.heading ? <h2>{card.heading}</h2> : null}
      <p>{card.line}</p>
      {label ? (
        <button type="button" className="rio-secondary" disabled={busy || wait > 0} onClick={() => void go()}>
          {label}
        </button>
      ) : null}
      {card.mode !== "reconnect" ? (
        <button type="button" className="rio-secondary" disabled={busy} onClick={dismiss}>
          Not now
        </button>
      ) : null}
      {shownError ? <ErrorText>{shownError}</ErrorText> : null}
    </section>
  );
}
