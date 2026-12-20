"use client";

import { useState, type FormEvent } from "react";
import { FAKE_RUNNER, TERMS_ERROR, type CheckState } from "../data";
import { TermsCheck } from "../terms-check";

export function CoachSignUpMock({ initial }: { initial: CheckState }) {
  const [name, setName] = useState<string>(FAKE_RUNNER.name);
  const [team, setTeam] = useState<string>(FAKE_RUNNER.team);
  const [adult, setAdult] = useState(true);
  const [goals, setGoals] = useState<string>(FAKE_RUNNER.goals);
  const [agreed, setAgreed] = useState(initial === "checked");
  const [error, setError] = useState(initial === "error" ? TERMS_ERROR : "");
  const [done, setDone] = useState(false);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!agreed) {
      setError(TERMS_ERROR);
      setDone(false);
      return;
    }
    setError("");
    setDone(true);
  }

  return (
    <form className="rio-hrm-form" onSubmit={submit} noValidate autoComplete="off">
      <div className="rio-hrm-field">
        <label htmlFor="hr-a02-name">Name</label>
        <input id="hr-a02-name" name="name" type="text" value={name} autoComplete="off" onChange={(event) => setName(event.target.value)} />
      </div>
      <div className="rio-hrm-field">
        <div className="rio-hrm-label-row">
          <label htmlFor="hr-a02-team">Team or club name</label>
          <span>Optional</span>
        </div>
        <input id="hr-a02-team" name="team" type="text" value={team} autoComplete="off" onChange={(event) => setTeam(event.target.value)} />
      </div>
      <div className="rio-hrm-field">
        <label className="rio-hrm-check" htmlFor="hr-a02-adult">
          <input
            id="hr-a02-adult"
            name="adult"
            type="checkbox"
            checked={adult}
            onChange={(event) => setAdult(event.target.checked)}
          />
          <span>I confirm I am 18 or older</span>
        </label>
      </div>
      <div className="rio-hrm-field">
        <label htmlFor="hr-a02-goals">Coaching goals and background</label>
        <textarea
          id="hr-a02-goals"
          name="goals"
          value={goals}
          autoComplete="off"
          onChange={(event) => setGoals(event.target.value)}
        />
      </div>
      <TermsCheck
        id="hr-a02-terms"
        checked={agreed}
        error={error}
        onChange={(next) => {
          setAgreed(next);
          if (next) setError("");
        }}
      />
      <button className="rio-hrm-primary" type="submit">
        Submit
      </button>
      {done ? <p className="rio-hrm-note">This mockup does not send a coach request.</p> : null}
    </form>
  );
}
