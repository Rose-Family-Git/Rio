"use client";

import { useState } from "react";
import { CoachDialog } from "./CoachDialog";
import { ErrorText } from "./ErrorText";
import { ApiError, api } from "@/lib/api";
import { raceBody } from "@/lib/calendar-race";
import { COPY, calendarDay, eventBody, writeProblem } from "@/lib/coach-dialogs";
import { numericInputMode } from "@/lib/numeric-input";
import { formatInputValue } from "@/lib/formatted-input";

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

const RACE_DISTANCES = [200, 400, 600] as const;

/** A smaller race on one calendar day. The day is the cell the runner tapped. */
export function AddRaceDialog({
  date,
  busy,
  problem,
  onClose,
  onSave,
}: {
  date: string;
  busy: boolean;
  problem: string;
  onClose: () => void;
  onSave: (meters: number, name: string) => void;
}) {
  const [choice, setChoice] = useState<number | "other">(400);
  const [other, setOther] = useState("");
  const [name, setName] = useState("");
  const [local, setLocal] = useState("");

  const save = () => {
    const meters = choice === "other" ? Number(other) : choice;
    const body = raceBody(Number.isFinite(meters) ? meters : 0, name);
    if ("error" in body) {
      setLocal(body.error);
      return;
    }
    setLocal("");
    onSave(body.meters, body.name || "");
  };

  return (
    <CoachDialog title="Add a race" testId="add-race" onClose={onClose}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          save();
        }}
      >
        <p className="rio-note">{date}</p>
        <fieldset className="rio-choice-set">
          <legend>Distance</legend>
          {RACE_DISTANCES.map((meters) => (
            <label key={meters} className="rio-check" htmlFor={`add-race-${meters}`}>
              <input
                id={`add-race-${meters}`}
                type="radio"
                name="race-meters"
                checked={choice === meters}
                onChange={() => setChoice(meters)}
              />
              {meters} m
            </label>
          ))}
          <label className="rio-check" htmlFor="add-race-other">
            <input
              id="add-race-other"
              type="radio"
              name="race-meters"
              checked={choice === "other"}
              onChange={() => setChoice("other")}
            />
            Other
          </label>
        </fieldset>
        {choice === "other" ? (
          <label className="rio-stack" htmlFor="add-race-meters">
            Meters
            <input
              id="add-race-meters"
              inputMode={numericInputMode("integer")}
              value={other}
              onChange={(event) => setOther(formatInputValue(event.target.value, "integer").slice(0, 3))}
            />
          </label>
        ) : null}
        <label className="rio-stack" htmlFor="add-race-name">
          Name
          <input id="add-race-name" value={name} maxLength={40} onChange={(event) => setName(event.target.value)} />
        </label>
        <p className="rio-note">Optional. Up to 40 characters.</p>
        <ErrorText>{local || problem}</ErrorText>
        <div className="rio-invite-actions">
          <button type="button" className="rio-secondary" onClick={onClose}>
            {COPY.close}
          </button>
          <button type="submit" className="rio-primary" disabled={busy}>
            Save
          </button>
        </div>
      </form>
    </CoachDialog>
  );
}
