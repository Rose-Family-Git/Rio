"use client";

import { useState } from "react";
import { CoachDialog } from "./CoachDialog";
import { ErrorText } from "./ErrorText";
import { ApiError, api } from "@/lib/api";
import { COPY, calendarDay, eventBody, writeProblem } from "@/lib/coach-dialogs";

type Athlete = { id: string; name: string };

/** Place a race or an event. A main race stays pending until the athlete accepts. */
export function AddEvent({
  teamId,
  athleteId,
  athleteName,
  athletes,
  teamWide,
  today,
  onClose,
  onSaved,
}: {
  teamId: string;
  athleteId: string | null;
  athleteName: string;
  athletes: Athlete[];
  teamWide: boolean;
  today: string;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const [day, setDay] = useState(calendarDay(today) ? today : "");
  const [kind, setKind] = useState<"race" | "event">("event");
  const [name, setName] = useState("");
  const [main, setMain] = useState(false);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  const place = () => {
    const targets = teamWide ? athletes : athleteId ? [{ id: athleteId, name: athleteName }] : [];
    if (targets.length === 0) {
      setProblem(COPY.noAthletes);
      return;
    }
    if (!calendarDay(day)) {
      setProblem(COPY.dateRequired);
      return;
    }
    const named = name.trim();
    if (!named) {
      setProblem(COPY.nameRequired);
      return;
    }
    const writes = [];
    for (const target of targets) {
      const body = eventBody({
        athleteId: target.id,
        day,
        kind,
        name: named,
        main: kind === "race" && main,
      });
      if (!body) {
        setProblem(kind === "event" && main ? COPY.kindRequired : COPY.nameRequired);
        return;
      }
      writes.push(body);
    }
    setBusy(true);
    setProblem("");
    void (async () => {
      try {
        for (const body of writes) {
          await api.placeEvent(teamId, body);
        }
        onSaved(kind === "race" && main ? COPY.proposedMain : COPY.placedEvent);
      } catch (caught) {
        setProblem(
          caught instanceof ApiError
            ? writeProblem({ status: caught.status, reason: caught.reason, message: caught.message }, COPY.tryAgain)
            : COPY.tryAgain,
        );
      } finally {
        setBusy(false);
      }
    })();
  };

  return (
    <CoachDialog title="Add a race or an event" testId="add-event" onClose={onClose}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          place();
        }}
      >
        <p className="rio-note">{COPY.mainPendingNote}</p>
        <p className="rio-note">{COPY.eventStored}</p>
        <p className="rio-note">{teamWide ? "Everyone on the team" : athleteName}</p>
        <label className="rio-stack" htmlFor="add-event-date">
          Date
          <input id="add-event-date" type="date" value={day} required onChange={(event) => setDay(event.target.value)} />
        </label>
        <label className="rio-stack" htmlFor="add-event-name">
          Name
          <input
            id="add-event-name"
            value={name}
            maxLength={80}
            required
            onChange={(event) => setName(event.target.value)}
          />
        </label>
        <fieldset className="rio-choice-set">
          <legend>Kind</legend>
          <label className="rio-check" htmlFor="add-event-race">
            <input
              id="add-event-race"
              type="radio"
              name="event-kind"
              checked={kind === "race"}
              onChange={() => setKind("race")}
            />
            Race
          </label>
          <label className="rio-check" htmlFor="add-event-kind">
            <input
              id="add-event-kind"
              type="radio"
              name="event-kind"
              checked={kind === "event"}
              onChange={() => {
                setKind("event");
                setMain(false);
              }}
            />
            Event
          </label>
        </fieldset>
        <label className="rio-check" htmlFor="add-event-main">
          <input
            id="add-event-main"
            type="checkbox"
            checked={kind === "race" && main}
            disabled={kind !== "race"}
            onChange={(event) => setMain(event.target.checked)}
          />
          Main race
        </label>
        <ErrorText>{problem}</ErrorText>
        <div className="rio-invite-actions">
          <button type="button" className="rio-secondary" onClick={onClose}>
            {COPY.close}
          </button>
          <button type="submit" className="rio-primary" disabled={busy || (teamWide && athletes.length === 0)}>
            Place
          </button>
        </div>
      </form>
    </CoachDialog>
  );
}
