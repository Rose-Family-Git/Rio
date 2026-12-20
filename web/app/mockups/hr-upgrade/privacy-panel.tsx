"use client";

import { useState } from "react";
import { DELETE_CONFIRM, DELETE_DONE, HR_OPT_IN_HELP, HR_OPT_IN_LABEL, type PrivacyState } from "./data";

export function PrivacyMock({ initial }: { initial: PrivacyState }) {
  const [optIn, setOptIn] = useState(initial === "on" || initial === "confirm");
  const [confirmDelete, setConfirmDelete] = useState(initial === "confirm");
  const [deleted, setDeleted] = useState(initial === "deleted");

  return (
    <div className="rio-hrm-panel">
      <div className="rio-hrm-tabs" role="tablist" aria-label="Settings">
        <span>Account</span>
        <span>Training & logging</span>
        <span aria-current="page">Data & privacy</span>
      </div>
      <section className="rio-hrm-card">
        <h2>Privacy</h2>
        <label className="rio-hrm-toggle">
          <input
            type="checkbox"
            checked={optIn}
            onChange={(event) => {
              setOptIn(event.target.checked);
              setDeleted(false);
            }}
          />
          {HR_OPT_IN_LABEL}
        </label>
        <p className="rio-hrm-help">{HR_OPT_IN_HELP}</p>
        {confirmDelete ? (
          <div className="rio-hrm-card">
            <p>{DELETE_CONFIRM}</p>
            <div className="rio-hrm-actions">
              <button
                className="rio-hrm-secondary"
                type="button"
                onClick={() => {
                  setConfirmDelete(false);
                  setOptIn(false);
                  setDeleted(true);
                }}
              >
                Delete
              </button>
              <button className="rio-hrm-secondary" type="button" onClick={() => setConfirmDelete(false)}>
                Cancel
              </button>
            </div>
          </div>
        ) : (
          <button className="rio-hrm-secondary" type="button" onClick={() => setConfirmDelete(true)}>
            Delete my HR data
          </button>
        )}
        {deleted ? <p className="rio-hrm-note">{DELETE_DONE}</p> : null}
      </section>
    </div>
  );
}
