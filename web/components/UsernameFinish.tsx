"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, api } from "@/lib/api";
import { destinationAfterSignIn } from "@/lib/enter";
import { USERNAME_HINT, usernameProblem } from "@/lib/username";
import { useAuth } from "@/lib/auth";
import { needsTerms } from "@/lib/legal";
import { TermsGate } from "./TermsGate";
import { AuthBackdrop } from "./AuthBackdrop";
import { ErrorText } from "./ErrorText";
import { Footer, PhotoCredit } from "./Footer";
import { RequireUser } from "./RequireUser";

/**
 * The last step of email and Google sign-up, and the same form Settings
 * shows when an existing account has no username. Review Rio uses this
 * form when that page is opened with no username.
 */
export function UsernameFinish({ leaveHref }: { leaveHref?: string }) {
  return (
    <RequireUser title="Username">
      <UsernameForm leaveHref={leaveHref} />
    </RequireUser>
  );
}

function UsernameForm({ leaveHref }: { leaveHref?: string }) {
  const router = useRouter();
  const { athlete, refresh } = useAuth();
  const [draft, setDraft] = useState<string | null>(null);
  const [fetched, setFetched] = useState("");
  const username = draft ?? (String(athlete?.username || "").trim() || fetched);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (String(athlete?.username || "").trim()) return;
    let live = true;
    void api.username().then((state) => {
      if (!live) return;
      setFetched(String(state.username || "").trim());
    }).catch(() => undefined);
    return () => {
      live = false;
    };
  }, [athlete?.username]);

  if (needsTerms(athlete)) {
    return <TermsGate lede="Agree first. The username step comes after." onAccepted={() => void refresh()} />;
  }

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    const problem = usernameProblem(username);
    if (problem) {
      setError(problem);
      return;
    }
    setBusy(true);
    setError("");
    try {
      await api.saveUsername(username.trim());
      await refresh();
      if (leaveHref) router.replace(leaveHref);
      else if (athlete) router.replace(await destinationAfterSignIn(athlete));
      else router.replace("/home");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "That username is not available.");
      setBusy(false);
    }
  }

  return (
    <main className="auth-screen">
      <AuthBackdrop />
      {leaveHref ? (
        <header className="rio-username-leave">
          <Link href={leaveHref}>Back</Link>
          <Link href={leaveHref} aria-label="Close">
            Close
          </Link>
        </header>
      ) : null}
      <div className="rio-auth-card">
        <header className="rio-auth-hero">
          <p className="rio-synthetic">RIO</p>
          <h1>Pick a username</h1>
          <p className="rio-range">This is the name that shows. Your account name is not shown.</p>
        </header>
        {error ? <ErrorText>{error}</ErrorText> : null}
        <form onSubmit={onSubmit} noValidate>
          <label htmlFor="username">Username</label>
          <input
            id="username"
            name="username"
            autoComplete="username"
            value={username}
            onChange={(event) => setDraft(event.target.value)}
          />
          <p className="rio-field-hint">{USERNAME_HINT}</p>
          <button className="rio-primary" type="submit" disabled={busy}>
            {busy ? "Saving…" : "Save username"}
          </button>
        </form>
      </div>
      <PhotoCredit>Photo by Steve Pancrate on Pexels</PhotoCredit>
      <Footer onPhoto />
    </main>
  );
}
