"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import { Disclosure } from "./Disclosure";
import { ApiError, api, previewing } from "@/lib/api";
import { FOAM_AREAS, FOAM_DISCLAIMER, clock, foamRoutine } from "@/lib/foam-content";
import type { StretchSession } from "@/lib/stretch-content";
import type { FoamState } from "@/lib/types";
import { LoadError } from "./ErrorText";
import { VisualCheck } from "./VisualCheck";
import { ChunkList } from "./present/ChunkList";

export function FoamDay({
  date,
  session,
  hideDisclaimer = false,
  hideLibraryLink = false,
  checks = false,
  action,
  page = false,
}: {
  date: string;
  session?: StretchSession;
  hideDisclaimer?: boolean;
  hideLibraryLink?: boolean;
  checks?: boolean;
  action?: ReactNode;
  page?: boolean;
}) {
  const [state, setState] = useState<FoamState | null>(null);
  const [sessions, setSessions] = useState<StretchSession[]>([]);
  const [offline, setOffline] = useState(false);
  const [problem, setProblem] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    Promise.all([
      api.foam().catch((caught: unknown) => {
        if (caught instanceof ApiError && (caught.status === 404 || caught.status === 503)) return null;
        throw caught;
      }),
      api.currentSeason().catch(() => null),
    ])
      .then(([foam, season]) => {
        if (!live) return;
        setState(foam);
        setOffline(foam == null);
        const planSessions = season?.plan?.sessions;
        setSessions(Array.isArray(planSessions) ? planSessions : []);
      })
      .catch((caught: unknown) => {
        if (!live) return;
        setProblem(caught instanceof ApiError ? caught.message : "Foam rolling could not be loaded.");
      });
    return () => {
      live = false;
    };
  }, [date, attempt]);

  const known = session?.date === date ? [session, ...sessions.filter((item) => item.date !== date)] : sessions;
  const routine = date ? foamRoutine(date, known) : null;
  const done = (state?.completions ?? []).some((row) => row.date.slice(0, 10) === date);
  const canSave = state != null && !previewing() && state.today === date;

  const body = (
    <>
      {page ? <h2>Today&apos;s routine</h2> : null}
      {hideDisclaimer ? null : <p className="rio-medical">{FOAM_DISCLAIMER}</p>}
      {routine ? (
        <>
          <h3>{routine.label}</h3>
          {checks
            ? routine.areas.map((area) => (
                <div className="rio-support-today-row" key={area.id}>
                  <strong>
                    {area.name} · {clock(area.seconds)}
                  </strong>
                  <VisualCheck kind="foam" date={date} id={area.id} label={`Check ${area.name}`} />
                </div>
              ))
            : (
          <ChunkList items={routine.areas} itemKey={(area) => area.id}>
            {(area) => (
              <strong>
                {area.name} · {clock(area.seconds)}
              </strong>
            )}
          </ChunkList>
            )}
          {routine.areas.map((area) => (
            <p key={`${area.id}-how`}>
              <strong>{area.name}.</strong> {area.howTo}
            </p>
          ))}
          {canSave ? (
            <button
              type="button"
              className={done ? "rio-secondary" : "rio-primary"}
              disabled={busy}
              onClick={() => {
                setBusy(true);
                setProblem("");
                void api
                  .foamComplete(!done)
                  .then(setState)
                  .catch((caught: unknown) => {
                    setProblem(caught instanceof ApiError ? caught.message : "That could not be saved.");
                  })
                  .finally(() => setBusy(false));
              }}
            >
              {done ? "Done" : "Mark done"}
            </button>
          ) : null}
        </>
      ) : null}
      {offline ? <p className="rio-note">Saving is unavailable until the foam-rolling table is in place.</p> : null}
      {problem ? <LoadError message={problem} onRetry={() => setAttempt((value) => value + 1)} /> : null}
      {hideLibraryLink ? null : (
      <p className="rio-stretch-link">
        <Link href="/foam">Open Foam rolling page</Link>
      </p>
      )}
    </>
  );

  return (
    <section className="rio-foam-block" aria-label="Foam rolling">
      {page ? body : (
        <Disclosure className="rio-prep-block" title="Foam rolling" action={action}>
          {body}
        </Disclosure>
      )}
    </section>
  );
}

export function FoamLibrary() {
  return (
    <div className="rio-lib-cards">
      {FOAM_AREAS.map((area) => (
        <article key={area.id} className="rio-lib-card">
          <h3>{area.name}</h3>
          <p>60 s after a hard day or a long run · 30 s when it is optional</p>
          <p>{area.howTo}</p>
        </article>
      ))}
    </div>
  );
}

/** Today's foam routine for the foam page. Fetches only after the page is signed in. */
export function FoamToday({ date }: { date: string }) {
  if (!date) return null;
  return <FoamDay date={date} hideDisclaimer hideLibraryLink checks page />;
}
