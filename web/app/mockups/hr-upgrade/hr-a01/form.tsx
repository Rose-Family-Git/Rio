"use client";

import { useState, type FormEvent } from "react";
import { FAKE_RUNNER, TERMS_ERROR, type CheckState } from "../data";
import { TermsCheck } from "../terms-check";

export function CreateAccountMock({ initial }: { initial: CheckState }) {
  const [name, setName] = useState<string>(FAKE_RUNNER.name);
  const [email, setEmail] = useState<string>(FAKE_RUNNER.email);
  const [password, setPassword] = useState("");
  const [username, setUsername] = useState<string>(FAKE_RUNNER.username);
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
      <button className="rio-hrm-secondary" type="button">
        Continue with Google
      </button>
      <div className="rio-hrm-field">
        <label htmlFor="hr-a01-name">Name</label>
        <input id="hr-a01-name" name="name" type="text" value={name} autoComplete="off" onChange={(event) => setName(event.target.value)} />
      </div>
      <div className="rio-hrm-field">
        <label htmlFor="hr-a01-email">Email</label>
        <input id="hr-a01-email" name="email" type="email" value={email} autoComplete="off" onChange={(event) => setEmail(event.target.value)} />
      </div>
      <div className="rio-hrm-field">
        <label htmlFor="hr-a01-password">Password</label>
        <input
          id="hr-a01-password"
          name="password"
          type="password"
          value={password}
          autoComplete="off"
          onChange={(event) => setPassword(event.target.value)}
        />
        <p className="rio-hrm-help">At least 8 characters.</p>
      </div>
      <div className="rio-hrm-field">
        <label htmlFor="hr-a01-username">Username</label>
        <input
          id="hr-a01-username"
          name="username"
          type="text"
          value={username}
          autoComplete="off"
          onChange={(event) => setUsername(event.target.value)}
        />
        <p className="rio-hrm-help">Letters and digits. This is the name that shows. You can change it once every 30 days.</p>
      </div>
      <TermsCheck
        id="hr-a01-terms"
        checked={agreed}
        error={error}
        onChange={(next) => {
          setAgreed(next);
          if (next) setError("");
        }}
      />
      <button className="rio-hrm-primary" type="submit">
        Create account
      </button>
      {done ? <p className="rio-hrm-note">This mockup does not create an account.</p> : null}
    </form>
  );
}
