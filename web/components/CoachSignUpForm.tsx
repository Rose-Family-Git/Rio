"use client";

import { useState, type FormEvent } from "react";

export type FieldErrors = {
  name?: string;
  adult?: string;
  goals?: string;
};

export function CoachSignUpForm({
  busy,
  onSubmit,
}: {
  busy: boolean;
  onSubmit: (fields: { full_name: string; team_or_club: string; coaching_goals: string }) => Promise<void>;
}) {
  const [name, setName] = useState("");
  const [team, setTeam] = useState("");
  const [adult, setAdult] = useState(false);
  const [goals, setGoals] = useState("");
  const [errors, setErrors] = useState<FieldErrors>({});

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next: FieldErrors = {};
    if (name.trim() === "") next.name = "Enter your name.";
    if (!adult) next.adult = "Confirm you are 18 or older.";
    if (goals.trim() === "") next.goals = "Describe your coaching goals and background.";
    setErrors(next);
    if (next.name || next.adult || next.goals) return;
    await onSubmit({
      full_name: name.trim(),
      team_or_club: team.trim(),
      coaching_goals: goals.trim(),
    });
  }

  return (
    <form className="rio-cs-form" onSubmit={(event) => void submit(event)} noValidate autoComplete="off">
      <div className="rio-cs-field">
        <label htmlFor="cs-name">Name</label>
        <input
          id="cs-name"
          name="name"
          type="text"
          value={name}
          autoComplete="off"
          aria-invalid={errors.name ? true : undefined}
          aria-describedby={errors.name ? "cs-name-error" : undefined}
          onChange={(event) => setName(event.target.value)}
        />
        {errors.name ? (
          <p id="cs-name-error" className="rio-cs-error" role="alert">
            {errors.name}
          </p>
        ) : null}
      </div>
      <div className="rio-cs-field">
        <div className="rio-cs-label-row">
          <label htmlFor="cs-team">Team or club name</label>
          <span>Optional</span>
        </div>
        <input
          id="cs-team"
          name="team"
          type="text"
          value={team}
          autoComplete="off"
          onChange={(event) => setTeam(event.target.value)}
        />
      </div>
      <div className="rio-cs-field">
        <label className="rio-cs-check" htmlFor="cs-adult">
          <input
            id="cs-adult"
            name="adult"
            type="checkbox"
            checked={adult}
            aria-invalid={errors.adult ? true : undefined}
            aria-describedby={errors.adult ? "cs-adult-error" : undefined}
            onChange={(event) => setAdult(event.target.checked)}
          />
          <span>I confirm I am 18 or older</span>
        </label>
        {errors.adult ? (
          <p id="cs-adult-error" className="rio-cs-error" role="alert">
            {errors.adult}
          </p>
        ) : null}
      </div>
      <div className="rio-cs-field">
        <label htmlFor="cs-goals">Coaching goals and background</label>
        <textarea
          id="cs-goals"
          name="goals"
          value={goals}
          autoComplete="off"
          aria-invalid={errors.goals ? true : undefined}
          aria-describedby={errors.goals ? "cs-goals-error" : undefined}
          onChange={(event) => setGoals(event.target.value)}
        />
        {errors.goals ? (
          <p id="cs-goals-error" className="rio-cs-error" role="alert">
            {errors.goals}
          </p>
        ) : null}
      </div>
      <button className="rio-cs-primary" type="submit" disabled={busy}>
        Submit
      </button>
    </form>
  );
}
