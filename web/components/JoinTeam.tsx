"use client";

import { useState } from "react";
import { ApiError, api } from "@/lib/api";
import { defaultShare, joinAllowed, withHealth, type JoinTeamBody, type TeamHome, type TeamShare } from "@/lib/team";
import { ErrorText } from "./ErrorText";

export function JoinTeam({
  onJoined,
  onSkip,
}: {
  onJoined?: (home: TeamHome) => void;
  onSkip?: () => void;
}) {
  const [code, setCode] = useState("");
  const [adult, setAdult] = useState(false);
  const [share, setShare] = useState<TeamShare>(defaultShare());
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const ready = joinAllowed(adult, code);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!adult) {
      setProblem("Confirm you are 18 or older to join a team.");
      return;
    }
    if (!ready) {
      setProblem("Use an 8-character code.");
      return;
    }
    setBusy(true);
    setProblem("");
    const body: JoinTeamBody = { code: code.trim(), adult: true, ...share };
    try {
      const home = await api.joinTeam(body);
      onJoined?.(home);
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "That code did not match a team.");
    } finally {
      setBusy(false);
    }
  }

  function setHealth(on: boolean) {
    setShare((current) => withHealth(current, on));
  }

  return (
    <form className="rio-join-team" onSubmit={onSubmit} noValidate>
      <p className="rio-settings-note">Join with the code from your coach.</p>
      <label className="rio-stack" htmlFor="team-code">
        Team code
        <input
          id="team-code"
          value={code}
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck={false}
          maxLength={8}
          onChange={(event) => setCode(event.target.value)}
        />
      </label>
      <label className="rio-check" htmlFor="team-adult">
        <input
          id="team-adult"
          type="checkbox"
          checked={adult}
          onChange={(event) => setAdult(event.target.checked)}
        />
        I am 18 or older
      </label>
      <fieldset className="rio-choice-set">
        <legend>What your coach can see</legend>
        <label className="rio-toggle" htmlFor="team-plan">
          <input
            id="team-plan"
            type="checkbox"
            checked={share.plan}
            onChange={(event) => setShare((current) => ({ ...current, plan: event.target.checked }))}
          />
          Plan
        </label>
        <label className="rio-toggle" htmlFor="team-results">
          <input
            id="team-results"
            type="checkbox"
            checked={share.results}
            onChange={(event) => setShare((current) => ({ ...current, results: event.target.checked }))}
          />
          Results
        </label>
        <label className="rio-toggle" htmlFor="team-heart-rate">
          <input
            id="team-heart-rate"
            type="checkbox"
            checked={share.heart_rate}
            onChange={(event) => setHealth(event.target.checked)}
          />
          Heart rate
        </label>
        <label className="rio-toggle" htmlFor="team-injuries">
          <input
            id="team-injuries"
            type="checkbox"
            checked={share.injuries}
            onChange={(event) => setHealth(event.target.checked)}
          />
          Injuries
        </label>
        <label className="rio-toggle" htmlFor="team-recovery">
          <input
            id="team-recovery"
            type="checkbox"
            checked={share.recovery}
            onChange={(event) => setHealth(event.target.checked)}
          />
          Recovery routines
        </label>
      </fieldset>
      <p className="rio-settings-note">Heart rate, injuries, and recovery routines start off. They are one share.</p>
      {problem ? <ErrorText>{problem}</ErrorText> : null}
      <button className="rio-primary" type="submit" disabled={!ready || busy}>
        {busy ? "Joining" : "Join team"}
      </button>
      {onSkip ? (
        <button className="rio-secondary" type="button" onClick={onSkip} disabled={busy}>
          Skip for now
        </button>
      ) : null}
    </form>
  );
}
