"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ErrorText } from "./ErrorText";
import { Footer } from "./Footer";
import { Nav } from "./Nav";
import { PageSkeleton } from "./PageSkeleton";
import { RequireUser } from "./RequireUser";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { PHASE_NAMES, formatDate } from "@/lib/plan";
import {
  isCalendarDate,
  phaseLengthsLabel,
  seasonStartSundays,
  weekdayName,
  type SeasonStart,
} from "@/lib/season-start";

const TITLE = "When to start your 800 season";

export function WhenToStart() {
  return (
    <RequireUser title="When to start" pageClass="page-when">
      <WhenBody />
    </RequireUser>
  );
}

function WhenBody() {
  const { athlete } = useAuth();
  const [race, setRace] = useState("");
  const [problem, setProblem] = useState("");
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const raw = (params.get("race") || params.get("goal_date") || "").trim();
    if (raw) {
      if (isCalendarDate(raw)) {
        // eslint-disable-next-line react-hooks/set-state-in-effect
        setRace(raw);
        setProblem("");
      } else {
        setRace("");
        setProblem("That is not a calendar date.");
      }
      setReady(true);
      return;
    }
    let live = true;
    void api
      .currentSeason()
      .then((season) => {
        if (!live) return;
        const goal = (season?.inputs?.goal_date || "").trim();
        if (isCalendarDate(goal)) setRace(goal);
      })
      .catch(() => undefined)
      .finally(() => {
        if (live) setReady(true);
      });
    return () => {
      live = false;
    };
  }, []);

  if (!ready || !athlete) return <PageSkeleton title="When to start" pageClass="page-when" />;

  const dateFormat = athlete.prefs.date_format === "short" ? "short" : "iso";
  const built = buildStarts(race);
  const error = problem || built.error;

  return (
    <div className="page-when rio-v3">
      <Nav />
      <main>
        <header className="rio-hero">
          <h1>{TITLE}</h1>
          <p className="rio-range">Three Sundays for a 24, 16, or 8 week season.</p>
        </header>
        <form
          className="rio-race-date"
          onSubmit={(event) => {
            event.preventDefault();
          }}
        >
          <label htmlFor="race-date">Race date</label>
          <input
            id="race-date"
            type="date"
            value={race}
            autoComplete="off"
            aria-describedby="race-date-help"
            onChange={(event) => {
              setProblem("");
              setRace(event.target.value);
            }}
          />
          <p className="rio-note" id="race-date-help">
            The day of the 800. Each Sunday opens that many training weeks, through the week of this race.
          </p>
        </form>
        {error ? <ErrorText>{error}</ErrorText> : null}
        {!race && !error ? <p className="rio-note">Enter the day of the race.</p> : null}
        {built.options.length > 0 ? (
          <div className="rio-start-options" role="region" aria-live="polite" aria-label="Season starts">
            {built.options.map((option) => (
              <StartOption key={option.weeks} option={option} dateFormat={dateFormat} />
            ))}
          </div>
        ) : null}
        <Footer page="when-to-start" />
      </main>
    </div>
  );
}

function buildStarts(race: string): { options: SeasonStart[]; error: string } {
  if (!race) return { options: [], error: "" };
  try {
    return { options: seasonStartSundays(race), error: "" };
  } catch (caught) {
    const message = caught instanceof Error ? caught.message : "";
    return {
      options: [],
      error:
        message === "start_date is not a calendar date"
          ? "That race is too early for these seasons."
          : "That is not a calendar date.",
    };
  }
}

function StartOption({ option, dateFormat }: { option: SeasonStart; dateFormat: string }) {
  const href = `/start?start_date=${option.startDate}&goal_date=${option.goalDate}`;
  return (
    <article className="rio-card rio-start-option" data-reason={option.reasonCode} data-weeks={option.weeks}>
      <h2>{option.weeks}-week season</h2>
      <p>
        Start <time dateTime={option.startDate}>{weekdayName(option.startDate)}, {formatDate(option.startDate, dateFormat)}</time>.
      </p>
      <p>{phaseLengthsLabel(option.phaseLengths)}</p>
      <ol>
        {option.phaseLengths.map((weeks, index) => {
          if (weeks < 1) return null;
          const phase = String(index + 1);
          const name = PHASE_NAMES[phase] || `Phase ${phase}`;
          const count = weeks === 1 ? "1\u00A0week" : `${weeks}\u00A0weeks`;
          return (
            <li key={phase}>
              Phase {phase} — {name}, {count}
            </li>
          );
        })}
      </ol>
      <Link className="rio-start-use" href={href}>
        Use this {option.weeks}-week start
      </Link>
    </article>
  );
}
