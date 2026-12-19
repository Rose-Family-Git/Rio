"use client";

import { useState } from "react";
import { STATUS_LABEL, applicantsFor, type QueueApplicant, type QueueStatus, type QueueView } from "../data";

export function RequestQueue({ view }: { view: QueueView }) {
  const [rows, setRows] = useState<QueueApplicant[]>(() => applicantsFor(view));

  function setStatus(id: string, status: Exclude<QueueStatus, "pending">) {
    setRows((current) => current.map((row) => (row.id === id ? { ...row, status } : row)));
  }

  if (rows.length === 0) {
    return <p className="rio-cs-empty">No pending coach requests.</p>;
  }

  return (
    <ul className="rio-cs-queue">
      {rows.map((row) => (
        <li key={row.id} className="rio-cs-card">
          <h2>{row.name}</h2>
          <p>{row.email}</p>
          <p>Team or club: {row.team || "Not given"}</p>
          <p>Submitted: {row.submitted}</p>
          <p>Coaching goals and background: {row.goals}</p>
          <p className={`rio-cs-status rio-cs-status-${row.status}`}>Status: {STATUS_LABEL[row.status]}</p>
          {row.status === "pending" ? (
            <div className="rio-cs-actions">
              <button className="rio-cs-primary" type="button" onClick={() => setStatus(row.id, "approved")}>
                Approve
              </button>
              <button className="rio-cs-secondary" type="button" onClick={() => setStatus(row.id, "declined")}>
                Decline
              </button>
            </div>
          ) : null}
        </li>
      ))}
    </ul>
  );
}
