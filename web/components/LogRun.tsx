"use client";

import { useEffect, useRef, useState, type ClipboardEvent, type FormEvent } from "react";
import { ApiError, api, previewing } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { SAFETY_NOTE } from "@/lib/heart-rate";
import {
  DATE_LABEL,
  DELETE_LABEL,
  DISTANCE_HINT,
  ELAPSED_LABEL,
  HR_HINT,
  HR_LABEL,
  LOGGED_LABEL,
  LOG_RUN_TITLE,
  REPS_HINT,
  REPS_LABEL,
  TRACK_REPS_LABEL,
  distanceLabel,
  distanceUnitsOf,
  joinRepRows,
  logRunBody,
  shownDistance,
  shownElapsed,
  splitRepPaste,
  type ManualRun,
} from "@/lib/log-run";
import { numericInputMode } from "@/lib/numeric-input";
import { formatInputValue } from "@/lib/formatted-input";
import { ErrorText } from "./ErrorText";

const MAX_REPS = 32;
const START_REPS = 2;

function emptyReps(): string[] {
  return Array.from({ length: START_REPS }, () => "");
}

/** Log a rio-owned run. Heart rate is optional and is sent only when typed. */
export function LogRun({
  date,
  lockDate = false,
  showReps = false,
}: {
  date: string;
  lockDate?: boolean;
  showReps?: boolean;
}) {
  const { athlete } = useAuth();
  const units = distanceUnitsOf(athlete?.prefs.units);
  const distanceName = distanceLabel(units);
  const [day, setDay] = useState(date);
  const [distance, setDistance] = useState("");
  const [elapsed, setElapsed] = useState("");
  const [heart, setHeart] = useState("");
  const [repRows, setRepRows] = useState<string[]>(emptyReps);
  const [trackReps, setTrackReps] = useState(showReps);
  const [rows, setRows] = useState<ManualRun[]>([]);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const revision = useRef(0);
  const typed = useRef(0);
  const stamp = lockDate ? date : day;

  function noteTyping() {
    typed.current += 1;
  }

  useEffect(() => {
    let live = true;
    const seen = revision.current;
    api
      .manualRuns()
      .then((body) => {
        if (live && revision.current === seen) setRows(body.activities || []);
      })
      .catch(() => {
        if (live && revision.current === seen) setRows([]);
      });
    return () => {
      live = false;
    };
  }, []);

  const shown = rows
    .filter((row) => !lockDate || row.date === date)
    .slice()
    .sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : a.id < b.id ? 1 : -1));

  function resetFields() {
    setDistance("");
    setElapsed("");
    setHeart("");
    setRepRows(emptyReps());
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (busy || previewing()) return;
    const reps = trackReps ? joinRepRows(repRows) : "";
    const parsed = logRunBody({ date: stamp, distance, elapsed, heart, reps });
    if (!parsed.ok) {
      setProblem(parsed.error);
      return;
    }
    const submitted = { distance, elapsed, heart, repRows };
    const atSubmit = typed.current;
    resetFields();
    setBusy(true);
    setProblem("");
    try {
      const saved = await api.logRun(parsed.body);
      revision.current += 1;
      setRows(saved.activities || []);
      if (typed.current === atSubmit) resetFields();
    } catch (caught) {
      setDistance((current) => (current === "" ? submitted.distance : current));
      setElapsed((current) => (current === "" ? submitted.elapsed : current));
      setHeart((current) => (current === "" ? submitted.heart : current));
      setRepRows((current) => (current.every((row) => row === "") ? submitted.repRows : current));
      setProblem(caught instanceof ApiError ? caught.message : "That run could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    if (busy || previewing()) return;
    setBusy(true);
    setProblem("");
    try {
      const saved = await api.deleteRun(id);
      revision.current += 1;
      setRows(saved.activities || []);
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "That run could not be deleted.");
    } finally {
      setBusy(false);
    }
  }

  function pasteRep(index: number, event: ClipboardEvent<HTMLInputElement>) {
    const text = event.clipboardData.getData("text");
    const parts = splitRepPaste(text).map((part) => formatInputValue(part, "repClock"));
    if (parts.length < 2) return;
    event.preventDefault();
    noteTyping();
    setRepRows((current) => {
      const next = current.slice();
      let cursor = index;
      for (const part of parts) {
        if (cursor >= MAX_REPS) break;
        if (cursor >= next.length) next.push(part);
        else next[cursor] = part;
        cursor += 1;
      }
      return next;
    });
  }

  return (
    <section className="rio-card rio-log-run" aria-label={LOG_RUN_TITLE}>
      <p className="rio-mark-label">{LOG_RUN_TITLE}</p>
      {shown.map((row) => (
        <article className="rio-logged-run" key={row.id}>
          <p className="rio-mark-label">{LOGGED_LABEL}</p>
          <p className="rio-note">
            {DATE_LABEL} {row.date}
          </p>
          <p className="rio-note">
            {distanceName} {shownDistance(row.distance_m)}
          </p>
          <p className="rio-note">
            {ELAPSED_LABEL} {shownElapsed(row.elapsed_seconds)}
          </p>
          {row.laps?.length ? (
            <p className="rio-note">
              {REPS_LABEL} {row.laps.map((lap) => shownElapsed(lap.elapsed_seconds)).join(", ")}
            </p>
          ) : null}
          {typeof row.average_hr === "number" ? (
            <p className="rio-note">
              {HR_LABEL} {row.average_hr}
            </p>
          ) : null}
          <button type="button" className="rio-secondary" disabled={busy || previewing()} onClick={() => void remove(row.id)}>
            {DELETE_LABEL}
          </button>
        </article>
      ))}
      <form onSubmit={(event) => void save(event)} noValidate>
        <label htmlFor={`log-run-date-${date || "new"}`}>{DATE_LABEL}</label>
        <input
          id={`log-run-date-${date || "new"}`}
          type="date"
          value={stamp}
          readOnly={lockDate}
          required
          onChange={(event) => {
            if (!lockDate) {
              noteTyping();
              setDay(event.target.value);
            }
          }}
        />
        <label htmlFor={`log-run-distance-${date || "new"}`}>{distanceName}</label>
        <input
          id={`log-run-distance-${date || "new"}`}
          inputMode={numericInputMode("distance")}
          autoComplete="off"
          value={distance}
          required
          aria-describedby={`log-run-distance-hint-${date || "new"}`}
          onChange={(event) => {
            noteTyping();
            setDistance(formatInputValue(event.target.value, "distance"));
          }}
        />
        <p className="rio-note" id={`log-run-distance-hint-${date || "new"}`}>
          {DISTANCE_HINT}
        </p>
        <label htmlFor={`log-run-elapsed-${date || "new"}`}>{ELAPSED_LABEL}</label>
        <input
          id={`log-run-elapsed-${date || "new"}`}
          inputMode={numericInputMode("clock")}
          autoComplete="off"
          value={elapsed}
          required
          onChange={(event) => {
            noteTyping();
            setElapsed(formatInputValue(event.target.value, "elapsed", elapsed));
          }}
        />
        <label className="rio-log-run-toggle" htmlFor={`log-run-track-reps-${date || "new"}`}>
          <input
            id={`log-run-track-reps-${date || "new"}`}
            type="checkbox"
            checked={trackReps}
            onChange={(event) => {
              noteTyping();
              setTrackReps(event.target.checked);
            }}
          />
          {TRACK_REPS_LABEL}
        </label>
        {trackReps ? (
          <>
            {repRows.map((value, index) => (
              <div className="rio-log-run-rep" key={`rep-${index}`}>
                <label htmlFor={`log-run-rep-${date || "new"}-${index}`}>
                  Rep {index + 1}
                  <input
                    id={`log-run-rep-${date || "new"}-${index}`}
                    inputMode={numericInputMode("clock")}
                    autoComplete="off"
                    placeholder="mm:ss"
                    value={value}
                    aria-label={`Manual time ${index + 1}`}
                    aria-describedby={index === 0 ? `log-run-reps-hint-${date || "new"}` : undefined}
                    onPaste={(event) => pasteRep(index, event)}
                    onChange={(event) => {
                      noteTyping();
                      const next = formatInputValue(event.target.value, "repClock");
                      setRepRows((current) => current.map((row, rowIndex) => (rowIndex === index ? next : row)));
                    }}
                  />
                </label>
                {index > 0 ? (
                  <button
                    type="button"
                    className="rio-secondary rio-log-run-rep-remove"
                    aria-label={`Clear lap ${index + 1}`}
                    onClick={() => {
                      noteTyping();
                      setRepRows((current) => current.filter((_, rowIndex) => rowIndex !== index));
                    }}
                  >
                    ×
                  </button>
                ) : null}
              </div>
            ))}
            {repRows.length < MAX_REPS ? (
              <button
                type="button"
                className="rio-secondary"
                onClick={() => {
                  noteTyping();
                  setRepRows((current) => (current.length < MAX_REPS ? [...current, ""] : current));
                }}
              >
                Add rep
              </button>
            ) : null}
            <p className="rio-note" id={`log-run-reps-hint-${date || "new"}`}>
              {REPS_HINT}
            </p>
          </>
        ) : null}
        <label htmlFor={`log-run-hr-${date || "new"}`}>{HR_LABEL}</label>
        <input
          id={`log-run-hr-${date || "new"}`}
          inputMode={numericInputMode("integer")}
          value={heart}
          aria-describedby={`log-run-hr-hint-${date || "new"}`}
          autoComplete="off"
          onChange={(event) => {
            noteTyping();
            setHeart(formatInputValue(event.target.value, "integer"));
          }}
        />
        <p className="rio-note" id={`log-run-hr-hint-${date || "new"}`}>
          {HR_HINT}
        </p>
        <p className="rio-note">{SAFETY_NOTE}</p>
        <button className="rio-primary" type="submit" disabled={busy || previewing()}>
          {LOG_RUN_TITLE}
        </button>
      </form>
      {problem ? <ErrorText>{problem}</ErrorText> : null}
    </section>
  );
}
