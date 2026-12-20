"use client";

import { notFound } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { AddEvent } from "./AddEvent";
import { AssignExercises } from "./AssignExercises";
import { ErrorText, LoadError } from "./ErrorText";
import { Footer } from "./Footer";
import { InviteDialog } from "./InviteDialog";
import { Nav } from "./Nav";
import { PickWorkout } from "./PickWorkout";
import { RequireUser } from "./RequireUser";
import { TeamAthlete } from "./TeamAthlete";
import { TeamSettings } from "./TeamSettings";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useLoadDeadline } from "@/lib/skeleton";
import {
  STRAVA_NOTE,
  dateFormatOf,
  flagLabels,
  markText,
  unitsOf,
  withoutScores,
  type CoachAthlete,
  type CoachRoster,
  type CoachSession,
  type RosterAthlete,
} from "@/lib/team-home";

const NO_SESSIONS: CoachSession[] = [];

type OpenDialog =
  | { kind: "invite" }
  | { kind: "settings" }
  | { kind: "exercise"; teamWide: boolean }
  | { kind: "event"; teamWide: boolean }
  | { kind: "workout" }
  | null;

export function TeamView() {
  const { status, athlete } = useAuth();
  if (status === "in" && athlete?.role !== "coach") notFound();
  return (
    <RequireUser title="Team" pageClass="page-team">
      <TeamHome />
    </RequireUser>
  );
}

function TeamHome() {
  const { athlete } = useAuth();
  const units = unitsOf(athlete?.prefs.units);
  const dateFormat = dateFormatOf(athlete?.prefs.date_format);
  const today = athlete?.today || "";
  const [teamId, setTeamId] = useState("");
  const [roster, setRoster] = useState<CoachRoster | null>(null);
  const [selected, setSelected] = useState("");
  const [detail, setDetail] = useState<CoachAthlete | null>(null);
  const [pendingDetail, setPendingDetail] = useState(false);
  const [detailFailed, setDetailFailed] = useState(false);
  const [detailTick, setDetailTick] = useState(0);
  const [mode, setMode] = useState<"loading" | "empty" | "ready" | "error">("loading");
  const [problem, setProblem] = useState("");
  const [adult, setAdult] = useState(false);
  const [opening, setOpening] = useState(false);
  const [dialog, setDialog] = useState<OpenDialog>(null);
  const [note, setNote] = useState("");
  const [notes, setNotes] = useState<{ id: string; body: string }[]>([]);

  useEffect(() => {
    let live = true;
    void api
      .teamMine()
      .then((body) => {
        if (!live) return;
        const mine = withoutScores(body);
        const listed = Array.isArray(mine.notices) ? mine.notices : [];
        setNotes(listed.filter((item) => typeof item.id === "string" && typeof item.body === "string"));
        const id = mine.teams.find((team) => team.team_id)?.team_id || "";
        if (!id) {
          setMode("empty");
          return;
        }
        setTeamId(id);
        return api.teamRoster(id).then((next) => {
          if (!live) return;
          const clean = withoutScores(next);
          setRoster(clean);
          const first = clean.athletes[0]?.athlete_id || "";
          setSelected(first);
          setPendingDetail(Boolean(first));
          setDetailFailed(false);
          setMode("ready");
        });
      })
      .catch((caught: unknown) => {
        if (!live) return;
        setProblem(caught instanceof ApiError ? caught.message : "The team could not be loaded.");
        setMode("error");
      });
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    if (!teamId || !selected) return;
    let live = true;
    void api
      .teamAthlete(teamId, selected)
      .then((body) => {
        if (!live) return;
        setDetail(withoutScores(body));
        setPendingDetail(false);
        setDetailFailed(false);
      })
      .catch((caught: unknown) => {
        if (!live) return;
        setDetail(null);
        setPendingDetail(false);
        setDetailFailed(true);
        setProblem(caught instanceof ApiError ? caught.message : "That athlete could not be loaded.");
      });
    return () => {
      live = false;
    };
  }, [teamId, selected, detailTick]);

  const expireDetail = useCallback(() => {
    setPendingDetail(false);
    setDetailFailed(true);
  }, []);
  useLoadDeadline(pendingDetail, expireDetail);

  const retryDetail = useCallback(() => {
    setProblem("");
    setDetail(null);
    setDetailFailed(false);
    setPendingDetail(true);
    setDetailTick((tick) => tick + 1);
  }, []);

  const choose = (id: string) => {
    if (id === selected) return;
    setProblem("");
    setDetail(null);
    setDetailFailed(false);
    setPendingDetail(true);
    setSelected(id);
  };

  const openTeam = () => {
    if (adult !== true || opening) return;
    setOpening(true);
    setProblem("");
    void api
      .createTeam()
      .then((created) => {
        setTeamId(created.team_id);
        setRoster({
          team_id: created.team_id,
          strava_note: STRAVA_NOTE,
          reason_code: created.reason_code,
          athletes: [],
        });
        setMode("ready");
      })
      .catch((caught: unknown) => {
        setProblem(caught instanceof ApiError ? caught.message : "The team could not be opened.");
      })
      .finally(() => setOpening(false));
  };

  const closeDialog = useCallback(() => setDialog(null), []);
  const onWrote = useCallback(
    (message: string) => {
      setNote(message);
      setProblem("");
      setDialog(null);
      if (!teamId || !selected) return;
      void api
        .teamAthlete(teamId, selected)
        .then((body) => setDetail(withoutScores(body)))
        .catch((caught: unknown) => {
          setProblem(caught instanceof ApiError ? caught.message : "That athlete could not be loaded.");
        });
    },
    [selected, teamId],
  );

  const stravaNote = roster?.strava_note || STRAVA_NOTE;
  const row = roster?.athletes.find((item) => item.athlete_id === selected) || null;
  const people = (roster?.athletes || []).map((item) => ({
    id: item.athlete_id,
    name: item.display_name || "Athlete",
  }));
  const athleteName = detail?.display_name || row?.display_name || "Athlete";

  return (
    <div className="page-team">
      <Nav active="Team" />
      <main>
        <header className="rio-hero">
          <h1>Team</h1>
        </header>
        {mode === "loading" ? <p className="rio-wait">Loading</p> : null}
        {mode === "error" ? <LoadError message={problem} onRetry={() => window.location.reload()} /> : null}
        {note ? (
          <p className="rio-note" data-testid="team-write-note">
            {note}
          </p>
        ) : null}
        {mode === "empty" || mode === "ready" ? (
          <div className="rio-team-layout">
            <aside className="rio-team-roster" aria-label="Roster" data-testid="team-roster">
              <div className="rio-team-roster-head">
                <h2>Roster</h2>
                <div className="rio-team-roster-actions">
                  <button type="button" className="rio-secondary" disabled={!teamId} onClick={() => setDialog({ kind: "settings" })}>
                    Settings
                  </button>
                  <button type="button" className="rio-secondary" disabled={!teamId} onClick={() => setDialog({ kind: "invite" })}>
                    Invite
                  </button>
                </div>
              </div>
              <p className="rio-note" data-testid="team-strava-note">
                {stravaNote}
              </p>
              <h2>Notes</h2>
              {notes.length === 0 ? <p className="rio-empty">No notes yet.</p> : null}
              {notes.length > 0 ? (
                <ul className="rio-team-list" aria-label="Notes">
                  {notes.map((item) => (
                    <li key={item.id}>
                      <p>{item.body}</p>
                    </li>
                  ))}
                </ul>
              ) : null}
              {mode === "empty" ? (
                <form
                  className="rio-team-open"
                  onSubmit={(event) => {
                    event.preventDefault();
                    openTeam();
                  }}
                >
                  <p className="rio-empty">No athletes yet.</p>
                  <label className="rio-check">
                    <input type="checkbox" checked={adult} onChange={(event) => setAdult(event.target.checked)} />
                    I am 18 or older
                  </label>
                  <button type="submit" className="rio-primary" disabled={!adult || opening}>
                    Open a team
                  </button>
                </form>
              ) : null}
              {roster && roster.athletes.length === 0 ? <p className="rio-empty">No athletes yet.</p> : null}
              {roster && roster.athletes.length > 0 ? (
                <ul>
                  {roster.athletes.map((item) => (
                    <li key={item.athlete_id}>
                      <RosterButton item={item} selected={item.athlete_id === selected} onChoose={choose} />
                    </li>
                  ))}
                </ul>
              ) : null}
              {problem && mode === "ready" ? <ErrorText>{problem}</ErrorText> : null}
            </aside>
            <TeamAthlete
              athlete={row}
              detail={detail}
              pending={pendingDetail}
              known={!pendingDetail && !detailFailed && (detail != null || !selected)}
              failed={detailFailed && detail == null}
              onRetry={retryDetail}
              units={units}
              today={today}
              dateFormat={dateFormat}
              actions={
                selected ? (
                  <div className="rio-team-actions">
                    <button type="button" className="rio-secondary" onClick={() => setDialog({ kind: "exercise", teamWide: false })}>
                      Assign exercise
                    </button>
                    <button type="button" className="rio-secondary" onClick={() => setDialog({ kind: "event", teamWide: false })}>
                      Add event
                    </button>
                    <button type="button" className="rio-secondary" onClick={() => setDialog({ kind: "workout" })}>
                      Pick workout
                    </button>
                  </div>
                ) : null
              }
            />
          </div>
        ) : null}
        <Footer />
      </main>
      {dialog?.kind === "invite" && teamId ? (
        <InviteDialog teamId={teamId} dateFormat={dateFormat} onClose={closeDialog} />
      ) : null}
      {dialog?.kind === "settings" && teamId ? (
        <TeamSettings
          athleteCount={people.length}
          onClose={closeDialog}
          onInvite={() => setDialog({ kind: "invite" })}
          onAssign={() => setDialog({ kind: "exercise", teamWide: true })}
          onAddEvent={() => setDialog({ kind: "event", teamWide: true })}
        />
      ) : null}
      {dialog?.kind === "exercise" && teamId ? (
        <AssignExercises
          teamId={teamId}
          athleteId={dialog.teamWide ? null : selected || null}
          athleteName={athleteName}
          today={today}
          onClose={closeDialog}
          onSaved={onWrote}
        />
      ) : null}
      {dialog?.kind === "event" && teamId ? (
        <AddEvent
          teamId={teamId}
          athleteId={dialog.teamWide ? null : selected || null}
          athleteName={athleteName}
          athletes={people}
          teamWide={dialog.teamWide}
          today={today}
          onClose={closeDialog}
          onSaved={onWrote}
        />
      ) : null}
      {dialog?.kind === "workout" && teamId && selected ? (
        <PickWorkout
          teamId={teamId}
          athleteId={selected}
          athleteName={athleteName}
          sessions={detail?.sessions ?? NO_SESSIONS}
          pending={pendingDetail || (detail == null && !detailFailed)}
          today={today}
          dateFormat={dateFormat}
          onClose={closeDialog}
          onSaved={onWrote}
        />
      ) : null}
    </div>
  );
}

function RosterButton({
  item,
  selected,
  onChoose,
}: {
  item: RosterAthlete;
  selected: boolean;
  onChoose: (id: string) => void;
}) {
  const flags = flagLabels(item.flags);
  return (
    <button
      type="button"
      className={selected ? "rio-roster-row is-selected" : "rio-roster-row"}
      aria-current={selected ? "true" : undefined}
      onClick={() => onChoose(item.athlete_id)}
    >
      <span className="rio-roster-name">{item.display_name || "Athlete"}</span>
      <span className="rio-roster-mark">{markText(item.mark)}</span>
      {flags.length ? <span className="rio-roster-flags">{flags.join(" · ")}</span> : null}
    </button>
  );
}
