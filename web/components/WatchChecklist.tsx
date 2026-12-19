"use client";

import { INTERVALS_CONNECT } from "@/lib/activity-source";
import { checklistAction, type WatchBrand } from "@/lib/watch-brands";
import "./watch-checklist.css";

/** The checklist for the brand the runner just chose. */
export function WatchChecklist({
  brand,
  busy,
  onConnect,
  onUpload,
  onBack,
}: {
  brand: WatchBrand;
  busy: boolean;
  onConnect: () => void;
  onUpload: () => void;
  onBack: () => void;
}) {
  const upload = checklistAction(brand) === "upload";
  return (
    <section className="rio-watch-check" aria-label={`${brand.label} checklist`}>
      <h2>{brand.label}</h2>
      <ol>
        {brand.steps.map((step) => (
          <li key={step.id}>{step.text}</li>
        ))}
      </ol>
      {upload ? (
        <button type="button" className="rio-secondary" onClick={onUpload}>
          Upload
        </button>
      ) : (
        <button type="button" className="rio-secondary" disabled={busy} onClick={onConnect}>
          {INTERVALS_CONNECT}
        </button>
      )}
      <button type="button" className="rio-watch-back" disabled={busy} onClick={onBack}>
        All watches
      </button>
    </section>
  );
}
