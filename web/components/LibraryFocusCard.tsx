"use client";

import { useEffect, useId, useRef } from "react";
import { PosterPlay } from "./PosterPlay";
import { feedbackSurface } from "@/lib/feedback";
import { focusClipReady } from "@/lib/focus-clip";
import { focusPurposeWord } from "@/lib/library";
import type { LibraryFocus } from "@/lib/types";

type Props = {
  card: LibraryFocus;
  index: number;
  total: number;
  onClose: () => void;
  onPrev: () => void;
  onNext: () => void;
};

/** Focus card over the library. Close, back, Escape, and backdrop all dismiss it. */
export function LibraryFocusCard({ card, index, total, onClose, onPrev, onNext }: Props) {
  const titleId = useId();
  const closeRef = useRef<HTMLButtonElement>(null);
  const atStart = index <= 0;
  const atEnd = index >= total - 1;
  const purpose = focusPurposeWord(card.purpose) || card.purpose;

  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = previous;
      document.removeEventListener("keydown", onKey);
    };
  }, [onClose]);

  return (
    <div className="rio-lib-focus" role="presentation">
      <button type="button" className="rio-lib-focus-backdrop" aria-label="Dismiss overlay" onClick={onClose} />
      <div className="rio-lib-focus-panel" role="dialog" aria-modal="true" data-surface={feedbackSurface("choice")} aria-labelledby={titleId} data-testid="library-focus">
        <span className="rio-lib-focus-handle" aria-hidden="true" />
        <button type="button" className="rio-lib-focus-close" onClick={onClose} ref={closeRef} aria-label="Close">
          ×
        </button>
        <h2 id={titleId}>{card.name}</h2>
        {focusClipReady() ? <PosterPlay label={`Clip, ${card.name}`} /> : null}
        <p className="rio-lib-focus-description">{card.description}</p>
        <p className="rio-lib-focus-sets"><span className="rio-eyebrow">Sets and reps</span>{card.sets_and_reps}</p>
        {card.steps && card.steps.length > 0 ? (
          <div className="rio-lib-focus-steps">
            <h3>Steps</h3>
            <ol>{card.steps.map((step) => <li key={step}>{step}</li>)}</ol>
          </div>
        ) : null}
        <p className="rio-lib-focus-purpose"><span className="rio-eyebrow">Purpose</span>{purpose}</p>
        <p className="rio-lib-focus-pace"><span className="rio-eyebrow">Pace</span>{card.pace}</p>
        <div className="rio-lib-focus-footer rio-lib-focus-nav" role="group" aria-label="Nearby workouts">
          <button type="button" className="rio-secondary" aria-label="Previous workout" aria-disabled={atStart} onClick={() => { if (!atStart) onPrev(); }}>Previous</button>
          <button type="button" className="rio-secondary" aria-label="Next workout" aria-disabled={atEnd} onClick={() => { if (!atEnd) onNext(); }}>Next</button>
        </div>
      </div>
    </div>
  );
}
