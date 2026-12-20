"use client";

import { useState, type FormEvent } from "react";
import { FAKE_RUNNER, GATE_LEDE, GATE_LINES, type GateRole } from "../data";
import { TermsCheck } from "../terms-check";

export function TermsGateMock({ role }: { role: GateRole }) {
  const [agreed, setAgreed] = useState(false);
  const [accepted, setAccepted] = useState(false);
  const [loggedOut, setLoggedOut] = useState(false);
  const [username, setUsername] = useState("");
  const [usernameSaved, setUsernameSaved] = useState(false);

  function agree(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!agreed) return;
    setAccepted(true);
  }

  function saveUsername(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (username.trim() === "") return;
    setUsernameSaved(true);
  }

  if (loggedOut) {
    return (
      <section className="rio-hrm-gate">
        <h1>Logged out</h1>
        <p className="rio-hrm-lede">This mockup does not keep a session. Use the role switcher to open another screen.</p>
      </section>
    );
  }

  if (accepted && role === "username" && !usernameSaved) {
    return (
      <section className="rio-hrm-gate">
        <h1>Choose a username</h1>
        <p className="rio-hrm-lede">The Terms gate comes first. After a username is saved, routing continues as it does today.</p>
        <form className="rio-hrm-form" onSubmit={saveUsername} noValidate autoComplete="off">
          <div className="rio-hrm-field">
            <label htmlFor="hr-a03-username">Username</label>
            <input
              id="hr-a03-username"
              name="username"
              type="text"
              value={username}
              autoComplete="off"
              onChange={(event) => setUsername(event.target.value)}
            />
            <p className="rio-hrm-help">Letters and digits. This is the name that shows. You can change it once every 30 days.</p>
          </div>
          <button className="rio-hrm-primary" type="submit">
            Save username
          </button>
        </form>
      </section>
    );
  }

  if (accepted) {
    return (
      <section className="rio-hrm-gate">
        <h1>Agreed</h1>
        <p className="rio-hrm-lede">
          {role === "username"
            ? `Username ${username.trim() || FAKE_RUNNER.username} is saved in this preview only. Routing continues as it does today.`
            : "Routing continues as it does today. This mockup does not open the signed-in app."}
        </p>
      </section>
    );
  }

  return (
    <section className="rio-hrm-gate">
      <h1>Before you start</h1>
      <p className="rio-hrm-lede">{GATE_LEDE[role]}</p>
      <ul className="rio-hrm-gate-list">
        {GATE_LINES.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
      <form className="rio-hrm-form" onSubmit={agree} noValidate>
        <TermsCheck id="hr-a03-terms" checked={agreed} onChange={setAgreed} />
        <div className="rio-hrm-actions">
          <button className="rio-hrm-primary" type="submit" disabled={!agreed}>
            Agree and continue
          </button>
          <button className="rio-hrm-secondary" type="button" onClick={() => setLoggedOut(true)}>
            Log out
          </button>
        </div>
      </form>
    </section>
  );
}
