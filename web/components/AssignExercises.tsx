"use client";

import { useEffect, useState } from "react";
import { CoachDialog } from "./CoachDialog";
import { ErrorText } from "./ErrorText";
import { ApiError, api } from "@/lib/api";
import { COPY, calendarDay, exerciseBody, writeProblem } from "@/lib/coach-dialogs";

type MenuRow = { id: string; description: string };

/** Place one exercise from the frozen menu. A null athlete places it for every member. */
export function AssignExercises({
  teamId,
  athleteId,
  athleteName,
  today,
  onClose,
  onSaved,
}: {
  teamId: string;
  athleteId: string | null;
  athleteName: string;
  today: string;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const [menu, setMenu] = useState<MenuRow[] | null>(null);
  const [exerciseId, setExerciseId] = useState("");
  const [day, setDay] = useState(calendarDay(today) ? today : "");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    void api
      .library()
      .then((body) => {
        if (!live) return;
        const rows = (body.workouts || [])
          .filter((row) => row.id)
          .map((row) => ({ id: row.id, description: row.description || row.id }))
          .sort((a, b) => a.description.localeCompare(b.description));
        setMenu(rows);
        setExerciseId(rows[0]?.id || "");
      })
      .catch((caught: unknown) => {
        if (!live) return;
        setMenu([]);
        setProblem(caught instanceof ApiError ? caught.message : COPY.tryAgain);
      });
    return () => {
      live = false;
    };
  }, []);

  const ids = menu?.map((row) => row.id) || [];

  const assign = () => {
    const body = exerciseBody(day, exerciseId, ids, athleteId);
    if (!calendarDay(day)) {
      setProblem(COPY.dateRequired);
      return;
    }
    if (!body) {
      setProblem(COPY.notOnMenu);
      return;
    }
    setBusy(true);
    setProblem("");
    void api
      .placeExercises(teamId, body)
      .then(() => onSaved(COPY.placedExercise))
      .catch((caught: unknown) => {
        setProblem(
          caught instanceof ApiError
            ? writeProblem({ status: caught.status, reason: caught.reason, message: caught.message }, COPY.tryAgain)
            : COPY.tryAgain,
        );
      })
      .finally(() => setBusy(false));
  };

  return (
    <CoachDialog title="Assign an exercise" testId="assign-exercises" onClose={onClose}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          assign();
        }}
      >
        <p className="rio-note">{COPY.exerciseLead}</p>
        <p className="rio-note">{COPY.athleteLogs}</p>
        <p className="rio-note">{athleteId ? athleteName : "Everyone on the team"}</p>
        <label className="rio-stack" htmlFor="assign-exercise-date">
          Date
          <input
            id="assign-exercise-date"
            type="date"
            value={day}
            required
            onChange={(event) => setDay(event.target.value)}
          />
        </label>
        <label className="rio-stack" htmlFor="assign-exercise-id">
          Exercise
          {menu == null ? <p className="rio-wait">{COPY.loading}</p> : null}
          {menu != null ? (
            <select
              id="assign-exercise-id"
              value={exerciseId}
              disabled={menu.length === 0}
              onChange={(event) => setExerciseId(event.target.value)}
            >
              {menu.map((row) => (
                <option key={row.id} value={row.id}>
                  {row.description}
                </option>
              ))}
            </select>
          ) : null}
        </label>
        <ErrorText>{problem}</ErrorText>
        <div className="rio-invite-actions">
          <button type="button" className="rio-secondary" onClick={onClose}>
            {COPY.close}
          </button>
          <button type="submit" className="rio-primary" disabled={busy || menu == null || menu.length === 0}>
            Assign
          </button>
        </div>
      </form>
    </CoachDialog>
  );
}
