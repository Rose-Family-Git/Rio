"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import {
  PREVIEW_BAD_DATE,
  PREVIEW_BAD_TIME,
  gapLine,
  goalSplitPreview,
  localToday,
  parsePreviewClock,
  previewPayload,
  weeksLine,
  weeksToRace,
  writePreview,
  type LocalDay,
} from "@/lib/preview-800";
import { SAMPLE_WEEK } from "@/lib/sample-week";

export function Preview800() {
  const router = useRouter();
  const [current, setCurrent] = useState("");
  const [goal, setGoal] = useState("");
  const [raceDate, setRaceDate] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const [today, setToday] = useState<LocalDay | null>(null);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setToday(localToday());
  }, []);

  const currentTenths = parsePreviewClock(current);
  const goalTenths = parsePreviewClock(goal);
  const weeks = today && raceDate ? weeksToRace(today, raceDate) : null;
  const timesReady = currentTenths != null && goalTenths != null;
  const showLive = timesReady && weeks != null;
  const showResult = submitted || showLive;

  const currentError = (submitted || current.trim()) && currentTenths == null ? PREVIEW_BAD_TIME : "";
  const goalError = (submitted || goal.trim()) && goalTenths == null ? PREVIEW_BAD_TIME : "";
  const dateError = today && (submitted || raceDate) && weeks == null ? PREVIEW_BAD_DATE : "";

  const splits = useMemo(() => (goalTenths != null ? goalSplitPreview(goalTenths) : null), [goalTenths]);

  function carryAndGo() {
    const payload = previewPayload(current, goal, raceDate);
    if (payload && weeksToRace(today ?? localToday(), raceDate) != null) {
      try {
        writePreview(window.sessionStorage, payload);
      } catch {
        /* Private mode can throw. Continue to create-account. */
      }
    }
    router.push("/create-account");
  }

  return (
    <section className="rio-home-section rio-preview" aria-labelledby="preview-heading" data-home-section="preview">
      <h2 id="preview-heading">Try an 800 preview</h2>
      <form
        className="rio-preview-form"
        onSubmit={(event) => {
          event.preventDefault();
          setSubmitted(true);
        }}
      >
        <div className="rio-preview-fields">
          <label htmlFor="preview-current">
            Current 800m
            <input
              id="preview-current"
              inputMode="decimal"
              autoComplete="off"
              placeholder="2:02.9"
              value={current}
              aria-invalid={currentError ? true : undefined}
              aria-describedby={currentError ? "preview-current-error" : undefined}
              onChange={(event) => setCurrent(event.target.value)}
            />
          </label>
          <label htmlFor="preview-goal">
            Goal 800m
            <input
              id="preview-goal"
              inputMode="decimal"
              autoComplete="off"
              placeholder="2:02.9"
              value={goal}
              aria-invalid={goalError ? true : undefined}
              aria-describedby={goalError ? "preview-goal-error" : undefined}
              onChange={(event) => setGoal(event.target.value)}
            />
          </label>
          <label htmlFor="preview-race">
            Race date
            <input
              id="preview-race"
              type="date"
              value={raceDate}
              aria-invalid={dateError ? true : undefined}
              aria-describedby={dateError ? "preview-race-error" : undefined}
              onChange={(event) => setRaceDate(event.target.value)}
            />
          </label>
        </div>
        <button type="submit" className="rio-secondary">
          Show my preview
        </button>
      </form>
      <div className="rio-preview-results" aria-live="polite">
        {currentError ? (
          <p id="preview-current-error" className="rio-preview-error">
            {currentError}
          </p>
        ) : null}
        {goalError ? (
          <p id="preview-goal-error" className="rio-preview-error">
            {goalError}
          </p>
        ) : null}
        {dateError ? (
          <p id="preview-race-error" className="rio-preview-error">
            {dateError}
          </p>
        ) : null}
        {showResult && splits && currentTenths != null && goalTenths != null && weeks != null ? (
          <div className="rio-preview-out">
            <h3>Your goal splits</h3>
            <ul className="rio-preview-splits">
              <li>200m {splits.split200}</li>
              <li>400m {splits.split400}</li>
              <li>600m {splits.split600}</li>
              <li>Finish {splits.finish}</li>
            </ul>
            <p>{gapLine(currentTenths, goalTenths)}</p>
            <p>{weeksLine(weeks)}</p>
          </div>
        ) : null}
        <h3>Sample week 1</h3>
        <ul>
          {SAMPLE_WEEK.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
        <p>A sample week. Your season is built from your own times.</p>
        {showResult && splits && currentTenths != null && goalTenths != null && weeks != null ? (
          <p>
            <button type="button" className="rio-primary rio-preview-cta" onClick={() => carryAndGo()}>
              Sign up to build your full season
            </button>
          </p>
        ) : null}
      </div>
    </section>
  );
}
