"use client";

import { useState, type FormEvent } from "react";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { GATE_LINES, LEGAL_VERSION, TERMS_ERROR } from "@/lib/legal";
import { clearTermsRequired } from "@/lib/terms-flag";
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
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function agree(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!agreed) {
      setError(TERMS_ERROR);
      return;
    }
    setBusy(true);
    setError("");
    try {
      await api.acceptLegal(LEGAL_VERSION);
      clearTermsRequired();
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
        <p className="rio-terms-gate-links">
          Read the{" "}
          <a href="/terms" target="_blank" rel="noopener noreferrer">
            Terms
          </a>{" "}
          and{" "}
          <a href="/privacy" target="_blank" rel="noopener noreferrer">
            Privacy Policy
          </a>
          .
        </p>
        <form onSubmit={(event) => void agree(event)} noValidate>
          <TermsCheck
            id="terms-gate"
            checked={agreed}
            error={error}
            onChange={(next) => {
              setAgreed(next);
              if (next) setError("");
            }}
          />
          <div className="rio-terms-gate-actions">
            <button className="rio-primary" type="submit" disabled={!agreed || busy}>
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
