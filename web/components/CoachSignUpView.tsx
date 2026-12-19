"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Footer } from "./Footer";
import { Nav } from "./Nav";
import { RequireUser } from "./RequireUser";
import { CoachSignUpForm } from "./CoachSignUpForm";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import "./coach-signup.css";

type CoachRequest = {
  id: string;
  status: string;
  full_name: string;
  team_or_club: string;
  coaching_goals: string;
  created_at: string;
  reviewed_at: string | null;
};

export function CoachSignUpView() {
  return (
    <RequireUser>
      <CoachSignUpBody />
    </RequireUser>
  );
}

function CoachSignUpBody() {
  const { athlete } = useAuth();
  const [request, setRequest] = useState<CoachRequest | null | undefined>(undefined);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    api
      .coachRequestMe()
      .then((body) => {
        if (live) setRequest(body.request);
      })
      .catch((caught) => {
        if (!live) return;
        setError(caught instanceof ApiError ? caught.message : "The coach request could not be read.");
        setRequest(null);
      });
    return () => {
      live = false;
    };
  }, []);

  async function submit(fields: { full_name: string; team_or_club: string; coaching_goals: string }) {
    setBusy(true);
    setError("");
    try {
      const saved = await api.submitCoachRequest({
        ...fields,
        confirmed_adult_18_plus: true,
      });
      setRequest(saved.request);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The coach request could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  const status = request?.status;
  const showForm = request === null || status === "declined";
  const blocked = athlete?.role === "coach" || athlete?.role === "admin";

  return (
    <div className="rio-cs">
      <Nav />
      <main className="rio-cs-main">
        {request === undefined ? <p className="rio-wait">Loading</p> : null}
        {status === "approved" ? (
          <section className="rio-cs-banner">
            <h1>Coach sign-up</h1>
            <p>
              <Link href="/team">You&apos;re approved—open Coach Dashboard</Link>
            </p>
          </section>
        ) : null}
        {status === "pending" && request ? (
          <>
            <h1>Request submitted</h1>
            <p className="rio-cs-lede">Your coach request was submitted and is waiting for admin approval.</p>
            <p>This account stays an athlete account until an admin approves it.</p>
            <section className="rio-cs-card">
              <h2>Submitted request</h2>
              <p>Name: {request.full_name}</p>
              {request.team_or_club ? <p>Team or club: {request.team_or_club}</p> : null}
              <p>Coaching goals and background: {request.coaching_goals}</p>
            </section>
            <p>The admin has been emailed about this request.</p>
          </>
        ) : null}
        {status === "declined" ? (
          <>
            <h1>Coach sign-up</h1>
            <p className="rio-cs-lede">Your coach request wasn&apos;t approved</p>
          </>
        ) : null}
        {showForm && !blocked ? (
          <>
            {status !== "declined" ? (
              <>
                <h1>Coach sign-up</h1>
                <p className="rio-cs-lede">
                  Apply to coach. This account stays an athlete account until an admin approves the request.
                </p>
              </>
            ) : (
              <p className="rio-cs-lede">
                Apply to coach. This account stays an athlete account until an admin approves the request.
              </p>
            )}
            {error ? (
              <p className="rio-cs-error" role="alert">
                {error}
              </p>
            ) : null}
            <CoachSignUpForm busy={busy} onSubmit={submit} />
          </>
        ) : null}
        {blocked && status !== "approved" && status !== "pending" ? (
          <>
            <h1>Coach sign-up</h1>
            <p className="rio-cs-lede">This account cannot apply to coach.</p>
          </>
        ) : null}
      </main>
      <Footer />
    </div>
  );
}
