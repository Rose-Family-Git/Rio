"use client";

import { useState } from "react";
import { ApiError, api } from "@/lib/api";
import type { RaceWeek, RaceWeekItem } from "@/lib/types";
import { ErrorText } from "./ErrorText";

export function RaceWeekCard({
  card,
  digest,
  readOnly,
  onSaved,
}: {
  card: RaceWeek | null | undefined;
  digest: string;
  readOnly: boolean;
  onSaved: () => void;
}) {
  const [overlay, setOverlay] = useState<RaceWeek | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const shown = card?.visible ? (overlay ?? card) : null;

  async function save(body: { id: string; ticked: boolean } | { start_time: string }, fallback: string) {
    if (readOnly || busy) return;
    setBusy(true);
    setError("");
    try {
      const next = await api.saveRaceChecklist(body, digest);
      setOverlay(next);
      onSaved();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : fallback);
    } finally {
      setBusy(false);
    }
  }

  function tick(item: RaceWeekItem, ticked: boolean) {
    void save({ id: item.id, ticked }, "That item could not be saved.");
  }

  function saveStart(value: string) {
    if (!shown || (shown.start_time ?? "") === value) return;
    void save({ start_time: value }, "The start time could not be saved.");
  }

  if (!shown) return null;
  return (
    <section className="rio-race-week" aria-label="Race week">
      <h2>{shown.heading}</h2>
      <p>
        {shown.event} · {shown.shown_date}
      </p>
      <p>{shown.label}</p>
      <div className="rio-start">
        <label>
          Start time
          <input
            type="time"
            value={shown.start_time ?? ""}
            disabled={readOnly || busy}
            onChange={(event) => saveStart(event.target.value)}
          />
        </label>
        {shown.start_time && !readOnly ? (
          <button type="button" className="rio-secondary" disabled={busy} onClick={() => saveStart("")}>
            Clear start time
          </button>
        ) : null}
      </div>
      {shown.start_hint ? <p className="rio-note">{shown.start_hint}</p> : null}
      {shown.groups.map((group) => {
        const items = shown.items.filter((item) => item.group === group.id);
        if (items.length === 0) return null;
        return (
          <div key={group.id}>
            <h3>{group.title}</h3>
            <ul>
              {items.map((item) => (
                <li key={item.id}>
                  <label className="rio-check">
                    <input
                      type="checkbox"
                      checked={item.ticked}
                      disabled={readOnly || busy}
                      onChange={(event) => tick(item, event.target.checked)}
                    />
                    <span>{item.label}</span>
                    {item.when ? <span className="rio-when">{item.when}</span> : null}
                  </label>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
      {error ? <ErrorText>{error}</ErrorText> : null}
    </section>
  );
}
