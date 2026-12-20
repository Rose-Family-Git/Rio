"use client";

import Link from "next/link";
import { useState } from "react";
import { ApiError, api, previewing } from "@/lib/api";
import { hubActivityId, readLine, type StoredClassification } from "@/lib/classification-read";
import { ErrorText } from "./ErrorText";

export function ClassificationRead({
  classification,
  activityId,
  date,
  onFixLaps,
  onConfirmed,
}: {
  classification?: StoredClassification;
  activityId?: string;
  date?: string;
  onFixLaps?: () => void;
  onConfirmed?: (next: StoredClassification) => void;
}) {
  const line = readLine(classification);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [confirmed, setConfirmed] = useState(classification?.read_confirmed === true);
  if (!line) return null;
  const ident = hubActivityId(activityId);
  const sessionHref = date ? `/session?date=${encodeURIComponent(date)}&fix=laps` : "";

  return (
    <div className="rio-classify-read">
      <p className="rio-settings-note">{line}</p>
      {confirmed ? null : (
        <div className="rio-classify-actions">
          <button
            type="button"
            className="rio-secondary"
            disabled={busy || previewing() || !ident}
            onClick={() => {
              if (previewing() || !ident) return;
              setBusy(true);
              setError("");
              void api
                .looksRight(ident)
                .then((body) => {
                  setConfirmed(true);
                  onConfirmed?.(body.classification || { ...classification, read_confirmed: true });
                })
                .catch((caught: unknown) => {
                  setError(caught instanceof ApiError ? caught.message : "That read could not be saved.");
                })
                .finally(() => setBusy(false));
            }}
          >
            Looks right
          </button>
          {onFixLaps ? (
            <button type="button" className="rio-secondary" onClick={onFixLaps}>
              Fix laps
            </button>
          ) : sessionHref ? (
            <Link className="rio-secondary" href={sessionHref}>
              Fix laps
            </Link>
          ) : null}
        </div>
      )}
      {error ? <ErrorText>{error}</ErrorText> : null}
    </div>
  );
}
