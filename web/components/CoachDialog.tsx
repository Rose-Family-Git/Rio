"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";
import { feedbackSurface } from "@/lib/feedback";

/** The same dialog shell as the invite code. Escape and the backdrop dismiss it. */
export function CoachDialog({
  title,
  testId,
  onClose,
  children,
}: {
  title: string;
  testId: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const titleId = useId();
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    panelRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = previous;
      document.removeEventListener("keydown", onKey);
    };
  }, [onClose]);

  return (
    <div className="rio-invite">
      <button type="button" className="rio-invite-backdrop" aria-label={`Dismiss ${title}`} onClick={onClose} />
      <div
        className="rio-invite-panel"
        role="dialog"
        aria-modal="true"
        data-surface={feedbackSurface("choice")}
        aria-labelledby={titleId}
        data-testid={testId}
        tabIndex={-1}
        ref={panelRef}
      >
        <h2 id={titleId}>{title}</h2>
        {children}
      </div>
    </div>
  );
}
