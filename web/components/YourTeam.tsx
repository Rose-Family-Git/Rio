"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { coachChangeHeading, shareFromStored, type TeamMine } from "@/lib/team";
import { ErrorText } from "./ErrorText";
import { Expander } from "./Expander";
import { JoinTeam } from "./JoinTeam";

export function YourTeam({ framed = true, teams = false }: { framed?: boolean; teams?: boolean }) {
  const [home, setHome] = useState<TeamMine | null>(null);
  const [problem, setProblem] = useState("");
  const [note, setNote] = useState("");
  const [loading, setLoading] = useState(true);
  const [closed, setClosed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [leaveOk, setLeaveOk] = useState(false);
  const { athlete } = useAuth();

  useEffect(() => {
    if (!teams) return;
    let live = true;
    api
      .teamHome()
      .then((next) => {
        if (live) setHome(next);
      })
      .catch((caught) => {
        if (!live) return;
        if (caught instanceof ApiError && caught.status === 404) {
          setClosed(true);
          return;
        }
        setProblem(caught instanceof ApiError ? caught.message : "Your team could not be opened.");
      })
      .finally(() => {
        if (live) setLoading(false);
      });
    return () => {
      live = false;
    };
  }, [teams]);

  if (!teams) return null;

  const member = home?.membership ?? null;
  const share = shareFromStored(member?.share);
  const coach = member?.coach_name || "your coach";

  async function reload() {
    setHome(await api.teamHome());
  }

  async function saveShare(patch: { results?: boolean; health?: boolean }) {
    if (!member) return;
    setBusy(true);
    setProblem("");
    setNote("");
    try {
      const saved = await api.saveTeamShare(patch);
      await reload();
      setNote(saved.reason_code === "team_share_unchanged" ? "Sharing is unchanged." : "Sharing updated.");
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "Sharing could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  async function leave() {
    if (!leaveOk) {
      setProblem("Confirm to leave this team.");
      return;
    }
    setBusy(true);
    setProblem("");
    setNote("");
    try {
      await api.leaveTeam();
      await reload();
      setLeaveOk(false);
      setNote("You left the team. This takes effect the next time your coach opens it.");
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "You could not leave the team.");
    } finally {
      setBusy(false);
    }
  }

  async function decide(id: string, accept: boolean) {
    setBusy(true);
    setProblem("");
    setNote("");
    try {
      if (accept) await api.acceptProposal(id);
      else await api.declineProposal(id);
      await reload();
      setNote(accept ? "You accepted the main-race change." : "You declined the main-race change.");
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "That proposal could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  const body = (
    <div className="rio-your-team">
      {problem ? <ErrorText>{problem}</ErrorText> : null}
      {note ? <p className="rio-settings-note">{note}</p> : null}
      {loading ? <p className="rio-wait">Loading</p> : null}
      {!loading && closed ? <p className="rio-settings-note">Team join is not available.</p> : null}
      {athlete?.role !== "coach" && athlete?.role !== "admin" ? (
        <p className="rio-settings-note">
          <Link href="/coach-signup">Coach sign-up</Link>
        </p>
      ) : null}
      {!loading && !closed && member == null ? (
        <JoinTeam
          onJoined={() => {
            void reload().then(() => setNote("You joined the team."));
          }}
        />
      ) : null}
      {!loading && member ? (
        <>
          <p className="rio-settings-note">Coach: {coach}</p>
          <fieldset className="rio-choice-set">
            <legend>What your coach can see</legend>
            <label className="rio-toggle" htmlFor="team-share-plan">
              <input id="team-share-plan" type="checkbox" checked disabled />
              Plan
            </label>
            <label className="rio-toggle" htmlFor="team-share-results">
              <input
                id="team-share-results"
                type="checkbox"
                checked={share.results}
                disabled={busy}
                onChange={(event) => void saveShare({ results: event.target.checked })}
              />
              Results
            </label>
            <label className="rio-toggle" htmlFor="team-share-heart">
              <input
                id="team-share-heart"
                type="checkbox"
                checked={share.heart_rate}
                disabled={busy}
                onChange={(event) => void saveShare({ health: event.target.checked })}
              />
              Heart rate
            </label>
            <label className="rio-toggle" htmlFor="team-share-injuries">
              <input
                id="team-share-injuries"
                type="checkbox"
                checked={share.injuries}
                disabled={busy}
                onChange={(event) => void saveShare({ health: event.target.checked })}
              />
              Injuries
            </label>
            <label className="rio-toggle" htmlFor="team-share-recovery">
              <input
                id="team-share-recovery"
                type="checkbox"
                checked={share.recovery}
                disabled={busy}
                onChange={(event) => void saveShare({ health: event.target.checked })}
              />
              Recovery routines
            </label>
          </fieldset>
          <p className="rio-settings-note">Heart rate, injuries, and recovery routines start off. They are one share.</p>
          <h2>Notes</h2>
          {(home?.notices ?? []).length === 0 ? <p className="rio-settings-note">No notes yet.</p> : null}
          {(home?.notices ?? []).length > 0 ? (
            <ul className="rio-team-list" aria-label="Notes">
              {(home?.notices ?? []).map((item) => (
                <li key={item.id}>
                  <p>{item.body}</p>
                </li>
              ))}
            </ul>
          ) : null}
          <h2>Pending proposals</h2>
          {home && home.proposals.length === 0 ? <p className="rio-settings-note">No pending proposals.</p> : null}
          {home && home.proposals.length > 0 ? (
            <ul className="rio-team-list">
              {home.proposals.map((item) => (
                <li key={item.id}>
                  <p>{item.summary}</p>
                  <button type="button" className="rio-primary" disabled={busy} onClick={() => void decide(item.id, true)}>
                    Accept
                  </button>
                  <button type="button" className="rio-secondary" disabled={busy} onClick={() => void decide(item.id, false)}>
                    Decline
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
          <p className="rio-settings-note">Accepting records your yes on this proposal.</p>
          <h2>{coachChangeHeading(coach)}</h2>
          {home && home.changes.length === 0 ? <p className="rio-settings-note">Nothing from {coach} yet.</p> : null}
          {home && home.changes.length > 0 ? (
            <ul className="rio-team-list">
              {home.changes.map((item) => (
                <li key={item.id}>
                  <p>{item.summary}</p>
                </li>
              ))}
            </ul>
          ) : null}
          <label className="rio-check" htmlFor="team-leave-confirm">
            <input
              id="team-leave-confirm"
              type="checkbox"
              checked={leaveOk}
              onChange={(event) => setLeaveOk(event.target.checked)}
            />
            Leave this team
          </label>
          <button type="button" className="rio-danger-button" disabled={!leaveOk || busy} onClick={() => void leave()}>
            Leave team
          </button>
          <p className="rio-settings-note">This takes effect the next time your coach opens the team.</p>
        </>
      ) : null}
    </div>
  );

  if (!framed) return body;
  return (
    <Expander id="toc-team" title="Your team">
      {body}
    </Expander>
  );
}
