"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, api, previewing } from "@/lib/api";
import {
  LOAD_LABEL,
  REPS_LABEL,
  SECONDS_LABEL,
  SETS_LABEL,
  SUPPORT_LOG_TITLE,
  SUPPORT_LOGGED,
  SUPPORT_NOTE,
  SUPPORT_SAVE,
  draftsFor,
  draftsFromSession,
  loggedLine,
  supportSessionBody,
  type SupportDraft,
  type SupportExercise,
  type SupportSession,
} from "@/lib/support-log";
import { numericInputMode } from "@/lib/numeric-input";
import { formatInputValue } from "@/lib/formatted-input";
import { ErrorText } from "./ErrorText";

/** Log one support session. Each exercise gets sets, reps or seconds, and load. */
export function SupportLog({
  part,
  day,
  title,
  exercises,
}: {
  part: string;
  day: string;
  title: string;
  exercises: readonly SupportExercise[];
}) {
  const key = exercises.map((exercise) => `${exercise.id}:${exercise.dose}:${exercise.measure}`).join("|");
  const scope = `${day}\n${part}\n${key}`;
  const scopeNow = useRef(scope);
  const revision = useRef(0);
  const [seen, setSeen] = useState(scope);
  const [saved, setSaved] = useState<SupportSession | null>(null);
  const [overrides, setOverrides] = useState<Record<string, SupportDraft> | null>(null);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  if (seen !== scope) {
    setSeen(scope);
    setSaved(null);
    setOverrides(null);
    setProblem("");
  }

  useEffect(() => {
    scopeNow.current = scope;
    revision.current += 1;
  }, [scope]);

  useEffect(() => {
    if (!day || !key) return;
    const gen = revision.current;
    let live = true;
    api
      .support(day)
      .then((state) => {
        if (!live || revision.current !== gen) return;
        const session = state.sessions.find((row) => row.day === day && row.part === part) ?? null;
        setSaved(session);
      })
      .catch((caught: unknown) => {
        if (!live || revision.current !== gen) return;
        if (caught instanceof ApiError && (caught.status === 404 || caught.status === 503)) return;
        setProblem(caught instanceof ApiError ? caught.message : "Support sessions could not be loaded.");
      });
    return () => {
      live = false;
    };
  }, [day, part, key, scope]);

  const matching = saved && saved.day === day && saved.part === part ? saved : null;
  const fields = overrides ?? (matching ? draftsFromSession(exercises, matching) : draftsFor(exercises));

  if (!day || exercises.length === 0) return null;

  function update(id: string, patch: Partial<SupportDraft>) {
    setOverrides((current) => {
      const base = current ?? (matching ? draftsFromSession(exercises, matching) : draftsFor(exercises));
      const previous = base[id];
      if (!previous) return current;
      return { ...base, [id]: { ...previous, ...patch } };
    });
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (busy || previewing()) return;
    const parsed = supportSessionBody({
      part,
      day,
      rows: exercises.map((exercise) => {
        const field = fields[exercise.id];
        return {
          id: exercise.id,
          measure: field?.measure ?? exercise.measure,
          sets: field?.sets ?? "",
          amount: field?.amount ?? "",
          load: field?.load ?? "",
        };
      }),
    });
    if (!parsed.ok) {
      setProblem(parsed.error);
      return;
    }
    const started = scope;
    const gen = ++revision.current;
    setBusy(true);
    setProblem("");
    try {
      const body = await api.supportLog(parsed.body);
      if (scopeNow.current !== started || revision.current !== gen) return;
      const session = body.sessions.find((row) => row.day === day && row.part === part) ?? null;
      setSaved(session);
      setOverrides(null);
    } catch (caught) {
      if (scopeNow.current !== started || revision.current !== gen) return;
      setProblem(caught instanceof ApiError ? caught.message : "That support session could not be saved.");
    } finally {
      if (scopeNow.current === started && revision.current === gen) setBusy(false);
    }
  }

  const names = new Map(exercises.map((exercise) => [exercise.id, exercise.name]));

  return (
    <section className="rio-log-run rio-support-log" aria-label={`Support log, ${title}`}>
      <p className="rio-mark-label">{SUPPORT_LOG_TITLE}</p>
      <p className="rio-note">{SUPPORT_NOTE}</p>
      {matching ? (
        <div className="rio-logged-run">
          <p className="rio-mark-label">{SUPPORT_LOGGED}</p>
          {matching.result.map((row) => (
            <p className="rio-note" key={row.id}>
              {loggedLine(names.get(row.id) || row.id, row)}
            </p>
          ))}
        </div>
      ) : null}
      <form onSubmit={(event) => void save(event)} noValidate>
        <div className="rio-support-log-grid">
        {exercises.map((exercise) => {
          const field = fields[exercise.id];
          const measure = field?.measure ?? exercise.measure;
          const base = `support-${part}-${exercise.id}`;
          return (
            <fieldset key={exercise.id}>
              <legend>{exercise.name}</legend>
              <p className="rio-note rio-support-dose">{exercise.dose}</p>
              <div className="rio-support-fields">
              <label htmlFor={`${base}-sets`}>{SETS_LABEL}
              <input
                id={`${base}-sets`}
                inputMode={numericInputMode("integer")}
                autoComplete="off"
                value={field?.sets ?? ""}
                onChange={(event) => update(exercise.id, { sets: formatInputValue(event.target.value, "integer") })}
              />
              </label>
              <label htmlFor={`${base}-amount`}>{measure === "seconds" ? SECONDS_LABEL : REPS_LABEL}
              <input
                id={`${base}-amount`}
                inputMode={numericInputMode("integer")}
                autoComplete="off"
                value={field?.amount ?? ""}
                onChange={(event) => update(exercise.id, { amount: formatInputValue(event.target.value, "integer") })}
              />
              </label>
              <label className="rio-support-load" htmlFor={`${base}-load`}>{LOAD_LABEL}
              <input
                id={`${base}-load`}
                inputMode={numericInputMode("decimal")}
                autoComplete="off"
                value={field?.load ?? ""}
                onChange={(event) => update(exercise.id, { load: formatInputValue(event.target.value, "decimal") })}
              />
              </label>
              </div>
            </fieldset>
          );
        })}
        </div>
        <button className="rio-primary" type="submit" disabled={busy || previewing()}>
          {SUPPORT_SAVE}
        </button>
      </form>
      {problem ? <ErrorText>{problem}</ErrorText> : null}
    </section>
  );
}
