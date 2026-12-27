"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { BodyMap } from "./BodyMap";
import { Disclosure } from "./Disclosure";
import { Footer } from "./Footer";
import { Nav } from "./Nav";
import { RequireUser } from "./RequireUser";
import { ApiError, api, isSignedOut, termsRequired } from "@/lib/api";
import { useLoadDeadline } from "@/lib/skeleton";
import { useAuth } from "@/lib/auth";
import { EXERCISE_AREAS, SHARP_MESSAGE, regionById, stretchSupportExercises, type Exercise, type StretchType } from "@/lib/stretch-content";
import {
  DYNAMIC_WARMUP_TITLE,
  HOLD_AFTER_TITLE,
  SORE_SPOT_NOTE,
  filterExercises,
  prescribe,
  spotState,
  weekLabel,
  weekProgress,
  type ExtraSlot,
  type PlacedExtra,
  type Routine,
  type SoreSpot,
  type StretchSession,
} from "@/lib/stretch";
import type { StretchState } from "@/lib/types";
import { LoadError } from "./ErrorText";
import { SupportLog } from "./SupportLog";
import { VisualCheck } from "./VisualCheck";

type Mode = "loading" | "ready" | "error";

function WeekBar({ done, listed }: { done: number; listed: number }) {
  const max = Math.max(done, listed, 1);
  const width = Math.min(100, Math.round((done / max) * 100));
  return (
    <div
      className="rio-week-bar"
      role="progressbar"
      aria-valuemin={0}
      aria-valuenow={done}
      aria-valuemax={max}
      aria-labelledby="stretch-week"
    >
      <span style={{ width: `${width}%` }} />
    </div>
  );
}

function whenLine(routine: Routine): string {
  if (routine.slot === "warm-up") {
    if (routine.kind === "race") return "Before the race";
    if (routine.kind === "long") return "Before the long run";
    if (routine.kind === "easy" || routine.kind === "rest") return "To start";
    return "Before the run";
  }
  if (routine.kind === "long") return "After the long run";
  if (routine.kind === "race") return "Stay loose";
  if (routine.kind === "easy" || routine.kind === "rest") return "Then";
  return "After the run";
}

function typeLabel(type: StretchType): string {
  return type === "D" ? "Dynamic" : "Static";
}

function ExerciseBlock({
  exercise,
  where,
  reason,
  date,
}: {
  exercise: Exercise;
  where?: string;
  reason?: string;
  date?: string;
}) {
  return (
    <article className="rio-stretch-card" data-reason={reason}>
      {date ? (
        <VisualCheck kind="stretch" date={date} id={String(exercise.id)} label={`Check ${exercise.name}`} />
      ) : null}
      <h3>{exercise.name}</h3>
      {where ? <p className="rio-stretch-where">{where}</p> : null}
      <p className="rio-stretch-meta">
        {exercise.area} · {typeLabel(exercise.type)} · {exercise.dose}
      </p>
      <Disclosure title="Details">
        <p>{exercise.howTo}</p>
      </Disclosure>
    </article>
  );
}

function ExtraMoves({ extras, slot, day }: { extras: readonly PlacedExtra[]; slot: ExtraSlot; day: string }) {
  const rows = extras.filter((item) => item.slot === slot);
  if (rows.length === 0) return null;
  const warmup = slot === "warm-up";
  const title = warmup ? DYNAMIC_WARMUP_TITLE : HOLD_AFTER_TITLE;
  return (
    <div className="rio-stretch-extras" data-testid={warmup ? "stretch-extras-warmup" : "stretch-extras-after"}>
      <h3>{title}</h3>
      {rows.map((item) => (
        <ExerciseBlock key={item.exercise.id} exercise={item.exercise} where={item.where} reason={item.reason} date={day} />
      ))}
      <SupportLog
        part={warmup ? "stretch-extra-warmup" : "stretch-extra-after"}
        day={day}
        title={title}
        exercises={stretchSupportExercises(rows.map((item) => item.exercise))}
      />
    </div>
  );
}

export function StretchView() {
  return (
    <RequireUser title="Stretching" pageClass="page-stretch">
      <StretchBody />
    </RequireUser>
  );
}

function StretchBody() {
  const { athlete, status } = useAuth();
  const statusRef = useRef(status);
  useEffect(() => {
    statusRef.current = status;
  }, [status]);
  const [mode, setMode] = useState<Mode>("loading");
  const [problem, setProblem] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<StretchState | null>(null);
  const [session, setSession] = useState<StretchSession | null>(null);
  const [sessions, setSessions] = useState<StretchSession[]>([]);
  const [picked, setPicked] = useState<string | null>(null);
  const [area, setArea] = useState("All");
  const [kind, setKind] = useState<StretchType | "All">("All");
  const [busy, setBusy] = useState("");
  const busyRef = useRef("");

  useEffect(() => {
    let live = true;
    Promise.all([api.stretch(), api.currentSeason()])
      .then(([stretch, season]) => {
        if (!live) return;
        const planSessions = season?.plan?.sessions;
        const list = Array.isArray(planSessions) ? planSessions : [];
        const match = list.find((row) => row.date === stretch.today);
        setState(stretch);
        setSessions(list);
        setSession(match ?? null);
        setProblem("");
        setMode("ready");
      })
      .catch((caught) => {
        if (!live) return;
        if (isSignedOut(caught) && statusRef.current !== "in") return;
        if (termsRequired(caught)) return;
        setProblem(caught instanceof ApiError ? caught.message : "Stretching could not be loaded.");
        setMode("error");
      });
    return () => {
      live = false;
    };
  }, [attempt]);

  const expire = useCallback(() => {
    setProblem("Stretching could not be loaded.");
    setMode("error");
  }, []);
  useLoadDeadline(mode === "loading", expire);

  async function run(key: string, work: () => Promise<StretchState>) {
    if (busyRef.current) return;
    busyRef.current = key;
    setProblem("");
    const pending = work();
    setBusy(key);
    try {
      const next = await pending;
      setState(next);
    } catch (caught) {
      if (isSignedOut(caught) && statusRef.current !== "in") return;
      setProblem(caught instanceof ApiError ? caught.message : "That could not be saved.");
    } finally {
      busyRef.current = "";
      setBusy("");
    }
  }

  const compact = athlete?.prefs.compact === true;
  const today = state?.today || "";
  const spots: SoreSpot[] = state?.spots ?? [];
  const prescription = today
    ? prescribe({ today, session, sessions, spots, completions: state?.completions ?? [] })
    : null;
  const progress = today ? weekProgress(state?.completions ?? [], today) : null;
  const library = filterExercises(area, kind);
  const pickedRegion = picked ? regionById(picked) : undefined;
  const pickedSpot = picked ? spots.find((spot) => spot.region === picked && !spot.cleared) : undefined;

  return (
    <div className={compact ? "page-stretch rio-v3 is-compact" : "page-stretch rio-v3"}>
      <Nav active="Stretching" />
      <main>
        <header className="rio-hero">
          <h1>Stretching</h1>
          <p className="rio-range">A short routine for today, taken from the plan.</p>
        </header>
        <Disclosure title="How today's routine is chosen">
          <p className="rio-train-copy">The date changes which version you get, so the next day of the same kind is a different sequence.</p>
        </Disclosure>
        {mode === "loading" ? <p className="rio-wait">Loading</p> : null}
        {problem ? (
          <LoadError message={problem} testId="stretch-error" onRetry={() => setAttempt((value) => value + 1)} />
        ) : null}
        {mode === "ready" && prescription && progress ? (
          <>
            <section className="rio-stretch-today" data-testid="stretch-prescription" aria-labelledby="stretch-today">
              <p className="rio-index">Today · {prescription.kindLabel}</p>
              <h2 id="stretch-today">Today&apos;s prescription</h2>
              <p className="rio-stretch-week" id="stretch-week" data-testid="stretch-week">
                {weekLabel(progress)}
              </p>
              <WeekBar done={progress.routines} listed={prescription.routines.length} />
              {prescription.checkIns.map((region) => (
                <div key={region.id} className="rio-stretch-check">
                  <p>
                    <strong>{region.label}.</strong> Still bothering you?
                  </p>
                  <div className="rio-stretch-actions">
                    <button type="button" className="rio-primary" disabled={busy !== ""} onClick={() => void run(`yes-${region.id}`, () => api.stretchCheckIn(region.id, true))}>
                      Yes
                    </button>
                    <button type="button" className="rio-secondary" disabled={busy !== ""} onClick={() => void run(`no-${region.id}`, () => api.stretchCheckIn(region.id, false))}>
                      No
                    </button>
                  </div>
                </div>
              ))}
              {spots
                .filter((spot) => spotState(spot, today) === "active")
                .map((spot) => {
                  const region = regionById(spot.region);
                  if (!region) return null;
                  return (
                    <p key={spot.region} className="rio-stretch-active">
                      {region.label} · {spot.severity === "mild" ? "Mild" : "Moderate"}
                      <button type="button" disabled={busy !== ""} onClick={() => void run(`clear-${spot.region}`, () => api.stretchClear(spot.region))}>
                        Clear
                      </button>
                    </p>
                  );
                })}
              {prescription.sharp.map((region) => (
                <div key={region.id} className="rio-stretch-sharp" data-testid="sharp-message">
                  <p>
                    <strong>{region.label}.</strong> {SHARP_MESSAGE}
                  </p>
                  <button type="button" className="rio-secondary" disabled={busy !== ""} onClick={() => void run(`clear-${region.id}`, () => api.stretchClear(region.id))}>
                    Clear
                  </button>
                </div>
              ))}
              <ExtraMoves extras={prescription.extras} slot="warm-up" day={today} />
              <p className="rio-eyebrow">Your routines</p>
              {prescription.routines.map((item) => (
                <section key={item.routine.id} className="rio-stretch-routine" aria-labelledby={`routine-${item.routine.id}`}>
                  <div className="rio-stretch-routine-head">
                    <div>
                      <p className="rio-stretch-meta">{whenLine(item.routine)}</p>
                      <h3 id={`routine-${item.routine.id}`}>
                        {item.routine.name}
                        <span> · about {item.routine.minutes} min</span>
                      </h3>
                    </div>
                    <button
                      type="button"
                      className={item.done ? "rio-secondary" : "rio-primary"}
                      aria-pressed={item.done}
                      aria-label={item.done ? `Done today: ${item.routine.name}` : `Mark done: ${item.routine.name}`}
                      disabled={busy !== ""}
                      onClick={() => void run(item.routine.id, () => api.stretchComplete(item.routine.id, !item.done))}
                    >
                      {item.done ? "Done today" : "Mark done"}
                    </button>
                  </div>
                  {item.exercises.map((exercise) => (
                    <ExerciseBlock key={`${item.routine.id}-${exercise.id}`} exercise={exercise} date={today} />
                  ))}
                  <SupportLog
                    part={item.routine.id}
                    day={today}
                    title={item.routine.name}
                    exercises={stretchSupportExercises(item.exercises)}
                  />
                </section>
              ))}
              <ExtraMoves extras={prescription.extras} slot="after" day={today} />
            </section>
            <section className="rio-stretch-map" aria-labelledby="stretch-map">
              <h2 id="stretch-map">Sore spots</h2>
              <p className="rio-note">{SORE_SPOT_NOTE}</p>
              <BodyMap selected={picked} onPick={setPicked} />
              {pickedRegion ? (
                <div className="rio-severity" role="group" aria-label={`How ${pickedRegion.label} feels`}>
                  <h3>{pickedRegion.label}</h3>
                  <p>How does it feel?</p>
                  <div className="rio-stretch-actions">
                    <button type="button" className={pickedSpot?.severity === "mild" ? "rio-primary" : "rio-secondary"} aria-pressed={pickedSpot?.severity === "mild"} disabled={busy !== ""} onClick={() => void run("mild", () => api.stretchSpot(pickedRegion.id, "mild"))}>
                      Mild
                    </button>
                    <button type="button" className={pickedSpot?.severity === "moderate" ? "rio-primary" : "rio-secondary"} aria-pressed={pickedSpot?.severity === "moderate"} disabled={busy !== ""} onClick={() => void run("moderate", () => api.stretchSpot(pickedRegion.id, "moderate"))}>
                      Moderate
                    </button>
                    <button type="button" className={pickedSpot?.severity === "sharp" ? "rio-primary" : "rio-secondary"} aria-pressed={pickedSpot?.severity === "sharp"} disabled={busy !== ""} onClick={() => void run("sharp", () => api.stretchSpot(pickedRegion.id, "sharp"))}>
                      Sharp pain / getting worse
                    </button>
                    {pickedSpot ? (
                      <button type="button" className="rio-text-link" disabled={busy !== ""} onClick={() => void run("clear-picked", () => api.stretchClear(pickedRegion.id))}>
                        Clear
                      </button>
                    ) : null}
                  </div>
                </div>
              ) : null}
            </section>
            <section className="rio-stretch-library" data-testid="stretch-library" aria-labelledby="stretch-library-title">
              <h2 id="stretch-library-title">Exercise library</h2>
              <div className="rio-stretch-filters" role="group" aria-label="Body area">
                <button type="button" aria-pressed={area === "All"} onClick={() => setArea("All")}>
                  All areas
                </button>
                {EXERCISE_AREAS.map((name) => (
                  <button key={name} type="button" aria-pressed={area === name} onClick={() => setArea(name)}>
                    {name}
                  </button>
                ))}
              </div>
              <div className="rio-stretch-filters" role="group" aria-label="Dynamic or static">
                <button type="button" aria-pressed={kind === "All"} onClick={() => setKind("All")}>
                  All types
                </button>
                <button type="button" aria-pressed={kind === "D"} onClick={() => setKind("D")}>
                  Dynamic
                </button>
                <button type="button" aria-pressed={kind === "S"} onClick={() => setKind("S")}>
                  Static
                </button>
              </div>
              <p className="rio-lib-count">
                {library.length} {library.length === 1 ? "exercise" : "exercises"}
              </p>
              {library.map((exercise) => (
                <ExerciseBlock key={exercise.id} exercise={exercise} />
              ))}
            </section>
          </>
        ) : null}
        <Footer page="stretching" />
      </main>
    </div>
  );
}
