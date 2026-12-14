"use client";

import { useEffect, useState } from "react";
import { CoachDialog } from "./CoachDialog";
import { ErrorText } from "./ErrorText";
import { ApiError, api } from "@/lib/api";
import {
  COPY,
  lockBody,
  sessionLocked,
  workoutChoiceLabels,
  writeProblem,
} from "@/lib/coach-dialogs";
import { formatDate } from "@/lib/plan";
import type { CoachSession } from "@/lib/team-home";

/** Lock a day to one workout from the allowed list. Rio sets the pace. */
export function PickWorkout({
  teamId,
  athleteId,
  athleteName,
  sessions,
  pending,
  today,
  dateFormat,
  onClose,
  onSaved,
}: {
  teamId: string;
  athleteId: string;
  athleteName: string;
  sessions: CoachSession[];
  pending: boolean;
  today: string;
  dateFormat: string;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const days = sessions.map((session) => session.date).filter((item, index, all) => item && all.indexOf(item) === index);
  const fallback = days.includes(today) ? today : days.find((item) => item >= today) || days[0] || "";
  const [pickedDay, setPickedDay] = useState("");
  const day = pickedDay && days.includes(pickedDay) ? pickedDay : fallback;
  const [pickedId, setPickedId] = useState("");
  const [bundle, setBundle] = useState<{ day: string; ids: string[]; problem: string } | null>(null);
  const [saveProblem, setSaveProblem] = useState<{ day: string; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const ready = bundle?.day === day ? bundle : null;
  const allowed = ready ? ready.ids : null;
  const selected = allowed && allowed.includes(pickedId) ? pickedId : allowed?.[0] || "";
  const problem = (saveProblem?.day === day ? saveProblem.text : "") || ready?.problem || "";

  useEffect(() => {
    if (!day) return;
    let live = true;
    const requested = day;
    void api
      .allowedWorkouts(teamId, athleteId, requested)
      .then((body) => {
        if (!live) return;
        const ids = (body.workouts || []).filter((id) => typeof id === "string" && id.trim());
        setBundle({ day: requested, ids, problem: "" });
      })
      .catch((caught: unknown) => {
        if (!live) return;
        setBundle({
          day: requested,
          ids: [],
          problem:
            caught instanceof ApiError
              ? writeProblem({ status: caught.status, reason: caught.reason, message: caught.message }, COPY.tryAgain)
              : COPY.tryAgain,
        });
      });
    return () => {
      live = false;
    };
  }, [athleteId, day, teamId]);

  const choices = workoutChoiceLabels(allowed || []);
  const locked = sessionLocked(sessions.find((session) => session.date === day)?.reason_codes);
  const saveBody = lockBody(selected, allowed || []);

  const fail = (caught: unknown) => {
    setSaveProblem({
      day,
      text:
        caught instanceof ApiError
          ? writeProblem({ status: caught.status, reason: caught.reason, message: caught.message }, COPY.tryAgain)
          : COPY.tryAgain,
    });
  };

  const lock = () => {
    if (allowed == null) return;
    const body = lockBody(selected, allowed);
    if (!body) {
      setSaveProblem({ day, text: COPY.notAllowed });
      return;
    }
    setBusy(true);
    setSaveProblem(null);
    void api
      .lockSession(teamId, athleteId, day, body.template_id)
      .then(() => onSaved(COPY.locked))
      .catch(fail)
      .finally(() => setBusy(false));
  };

  const unlock = () => {
    setBusy(true);
    setSaveProblem(null);
    void api
      .unlockSession(teamId, athleteId, day)
      .then(() => onSaved(COPY.unlocked))
      .catch(fail)
      .finally(() => setBusy(false));
  };

  return (
    <CoachDialog title="Pick a workout" testId="pick-workout" onClose={onClose}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          lock();
        }}
      >
        <p className="rio-note">{COPY.rioSetsPace}</p>
        <p className="rio-note">{athleteName}</p>
        {pending ? <p className="rio-wait">{COPY.loading}</p> : null}
        {!pending && days.length === 0 ? <p className="rio-note">{COPY.missingDay}</p> : null}
        {days.length > 0 ? (
          <label className="rio-stack" htmlFor="pick-workout-day">
            Day
            <select id="pick-workout-day" value={day} onChange={(event) => setPickedDay(event.target.value)}>
              {days.map((item) => (
                <option key={item} value={item}>
                  {formatDate(item, dateFormat)}
                </option>
              ))}
            </select>
          </label>
        ) : null}
        {allowed == null && day ? <p className="rio-wait">{COPY.loading}</p> : null}
        {allowed != null && allowed.length === 0 && !problem ? <p className="rio-note">{COPY.notAllowed}</p> : null}
        {choices.length > 0 ? (
          <fieldset className="rio-choice-set">
            <legend>Workout</legend>
            <ul className="rio-workout-list" data-testid="workout-list">
              {choices.map((choice) => (
                <li key={choice.id}>
                  <label className="rio-check">
                    <input
                      type="radio"
                      name="coach-workout"
                      value={choice.id}
                      checked={selected === choice.id}
                      onChange={() => setPickedId(choice.id)}
                    />
                    {choice.label}
                  </label>
                </li>
              ))}
            </ul>
          </fieldset>
        ) : null}
        <ErrorText>{problem}</ErrorText>
        <div className="rio-invite-actions">
          <button type="button" className="rio-secondary" onClick={onClose}>
            {COPY.close}
          </button>
          {locked ? (
            <button type="button" className="rio-secondary" data-testid="unlock-session" disabled={busy} onClick={unlock}>
              Restore rio&apos;s session
            </button>
          ) : null}
          {days.length > 0 && allowed != null && allowed.length > 0 ? (
            <button type="submit" className="rio-primary" data-testid="lock-session" disabled={busy || saveBody == null}>
              Lock this day
            </button>
          ) : null}
        </div>
      </form>
    </CoachDialog>
  );
}
