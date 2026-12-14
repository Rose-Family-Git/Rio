"use client";

import { useState } from "react";
import { ApiError, api, previewing } from "@/lib/api";
import { ADJUST_COPY, adjustLine, missedCardLine } from "@/lib/adjust";
import { ErrorText } from "./ErrorText";

type Actual = { missed?: boolean; skipped?: boolean } | null | undefined;

export function MissedSessionCard({
  actual,
  reasonCodes,
}: {
  actual: Actual;
  reasonCodes?: string[];
}) {
  const line = missedCardLine(actual, reasonCodes);
  if (!line) return null;
  return (
    <section className="rio-missed-card" aria-label={ADJUST_COPY.missedTitle}>
      <h2>{ADJUST_COPY.missedTitle}</h2>
      <p>{line}</p>
    </section>
  );
}

export function SessionAdjust({
  date,
  templateId,
  quality,
  actual,
  reasonCodes,
  undo,
  readOnly,
  onSaved,
}: {
  date: string;
  templateId?: string;
  quality: boolean;
  actual: Actual;
  reasonCodes?: string[];
  undo?: boolean;
  readOnly?: boolean;
  onSaved: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [undoReady, setUndoReady] = useState(undo === true);
  if (!date || !templateId) return null;

  async function run(action: "too-hard" | "move" | "skip" | "undo") {
    if (readOnly || previewing() || busy) return;
    setBusy(true);
    setError("");
    try {
      const body =
        action === "undo"
          ? await api.undoDay()
          : action === "too-hard"
            ? await api.tooHard({ date })
            : action === "move"
              ? await api.moveDay({ date })
              : await api.skipDay({ date });
      const line = adjustLine(body.reason_code);
      setNote(line);
      if (body.reason_code === "undo_restored") setUndoReady(false);
      else if (body.committed === true) setUndoReady(true);
      onSaved();
    } catch (caught) {
      const refused =
        caught instanceof ApiError && caught.message === ADJUST_COPY.undoOnly;
      setError(
        caught instanceof ApiError ? caught.message : ADJUST_COPY.failed,
      );
      if (refused) setUndoReady(false);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="rio-adjust-block">
      <MissedSessionCard actual={actual} reasonCodes={reasonCodes} />
      <div className="rio-adjust">
        <button
          type="button"
          className="rio-secondary"
          disabled={busy || readOnly}
          aria-busy={busy}
          onClick={() => void run("too-hard")}
        >
          {ADJUST_COPY.tooHard}
        </button>
        {quality ? (
          <button
            type="button"
            className="rio-secondary"
            disabled={busy || readOnly}
            aria-busy={busy}
            onClick={() => void run("move")}
          >
            {ADJUST_COPY.move}
          </button>
        ) : null}
        <button
          type="button"
          className="rio-secondary"
          disabled={busy || readOnly}
          aria-busy={busy}
          onClick={() => void run("skip")}
        >
          {ADJUST_COPY.skip}
        </button>
        {undoReady || undo ? (
          <button
            type="button"
            className="rio-text-link"
            disabled={busy || readOnly}
            aria-busy={busy}
            onClick={() => void run("undo")}
          >
            {ADJUST_COPY.undo}
          </button>
        ) : null}
      </div>
      {undoReady || undo ? (
        <p className="rio-settings-note">{ADJUST_COPY.undoHint}</p>
      ) : null}
      {note ? <p className="rio-settings-note">{note}</p> : null}
      {error ? <ErrorText>{error}</ErrorText> : null}
    </div>
  );
}
