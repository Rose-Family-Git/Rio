"use client";

import { useEffect, useState } from "react";
import { ApiError, api } from "@/lib/api";
import "./coach-signup.css";

type QueueRow = {
  id: string;
  email: string;
  full_name: string;
  team_or_club: string;
  coaching_goals: string;
  status: string;
  created_at: string;
};

const STATUS_LABEL: Record<string, string> = {
  pending: "Pending",
  approved: "Approved",
  declined: "Declined",
};

function submittedOn(value: string): string {
  const day = value.slice(0, 10);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) return value;
  const date = new Date(`${day}T00:00:00Z`);
  return date.toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric", timeZone: "UTC" });
}

export function CoachRequestsQueue() {
  const [rows, setRows] = useState<QueueRow[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [confirmId, setConfirmId] = useState("");

  useEffect(() => {
    let live = true;
    api
      .adminCoachRequests()
      .then((body) => {
        if (live) setRows(body.requests);
      })
      .catch((caught) => {
        if (!live) return;
        if (caught instanceof ApiError && caught.status === 404) {
          setRows([]);
          return;
        }
        setError(caught instanceof ApiError ? caught.message : "Coach requests could not be read.");
        setRows([]);
      });
    return () => {
      live = false;
    };
  }, []);

  async function review(id: string, action: "approve" | "decline") {
    setBusy(id);
    setError("");
    try {
      const saved = action === "approve" ? await api.approveCoachRequest(id) : await api.declineCoachRequest(id);
      setRows((current) =>
        current ? current.map((row) => (row.id === id ? { ...row, status: saved.request.status } : row)) : current,
      );
      setConfirmId("");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "That coach request could not be saved.");
    } finally {
      setBusy("");
    }
  }

  return (
    <section className="rio-cs rio-cs-queue-wrap">
      <h2>Coach requests</h2>
      <p className="rio-cs-lede">Pending and reviewed coach applications.</p>
      {error ? (
        <p className="rio-cs-error" role="alert">
          {error}
        </p>
      ) : null}
      {rows && rows.length === 0 ? <p className="rio-cs-empty">No pending coach requests.</p> : null}
      {rows && rows.length > 0 ? (
        <ul className="rio-cs-queue">
          {rows.map((row) => (
            <li key={row.id} className="rio-cs-card">
              <h2>{row.full_name}</h2>
              <p>{row.email}</p>
              <p>Team or club: {row.team_or_club || "Not given"}</p>
              <p>Submitted: {submittedOn(row.created_at)}</p>
              <p>Coaching goals and background: {row.coaching_goals}</p>
              <p className={`rio-cs-status rio-cs-status-${row.status}`}>
                Status: {STATUS_LABEL[row.status] || row.status}
              </p>
              {row.status === "pending" ? (
                <div className="rio-cs-actions">
                  <button
                    className="rio-cs-primary"
                    type="button"
                    disabled={busy === row.id}
                    onClick={() => void review(row.id, "approve")}
                  >
                    Approve
                  </button>
                  {confirmId === row.id ? (
                    <button
                      className="rio-cs-secondary"
                      type="button"
                      disabled={busy === row.id}
                      onClick={() => void review(row.id, "decline")}
                    >
                      Confirm decline
                    </button>
                  ) : (
                    <button
                      className="rio-cs-secondary"
                      type="button"
                      disabled={busy === row.id}
                      onClick={() => setConfirmId(row.id)}
                    >
                      Decline
                    </button>
                  )}
                </div>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
