"use client";

import { useState, type FormEvent } from "react";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { AGE_ERROR, GATE_LINES, LEGAL_VERSION, TERMS_ERROR } from "@/lib/legal";
import { AgeCheck } from "./AgeCheck";
import { TermsCheck } from "./TermsCheck";
import "./terms-gate.css";

export function TermsGate({
  lede,
  onAccepted,
}: {
  lede?: string;
  onAccepted?: () => void;
}) {
  const { refresh, signOut } = useAuth();
  const [agreed, setAgreed] = useState(false);
  const [ageOk, setAgeOk] = useState(false);
  const [termsError, setTermsError] = useState("");
  const [ageError, setAgeError] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function agree(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!agreed) {
      setTermsError(TERMS_ERROR);
      setAgeError("");
      return;
    }
    if (!ageOk) {
      setAgeError(AGE_ERROR);
      setTermsError("");
      return;
    }
    setBusy(true);
    setTermsError("");
    setAgeError("");
    setError("");
    try {
      await api.acceptLegal(LEGAL_VERSION, "", true);
      await refresh();
      onAccepted?.();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The agreement could not be saved.");
      setBusy(false);
    }
  }

  return (
    <main className="rio-terms-gate">
      <section className="rio-terms-gate-card">
        <h1>Before you start</h1>
        <p className="rio-range">
          {lede || "This account has not agreed to the current Terms and Privacy Policy."}
        </p>
        <ul className="rio-terms-gate-list">
          {GATE_LINES.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
        <form onSubmit={(event) => void agree(event)} noValidate>
          <TermsCheck
            id="terms-gate"
            checked={agreed}
            error={termsError}
            onChange={(next) => {
              setAgreed(next);
              if (next) setTermsError("");
            }}
          />
          <AgeCheck
            id="terms-gate-age"
            checked={ageOk}
            error={ageError}
            onChange={(next) => {
              setAgeOk(next);
              if (next) setAgeError("");
            }}
          />
          {error ? (
            <p className="rio-field-error" role="alert">
              {error}
            </p>
          ) : null}
          <div className="rio-terms-gate-actions">
            <button className="rio-primary" type="submit" disabled={!agreed || !ageOk || busy}>
              Agree and continue
            </button>
            <button className="rio-secondary" type="button" onClick={() => void signOut()}>
              Log out
            </button>
          </div>
        </form>
      </section>
    </main>
  );
}
