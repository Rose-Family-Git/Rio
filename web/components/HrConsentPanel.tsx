"use client";

import { useEffect, useId, useState } from "react";
import { ApiError, api } from "@/lib/api";
import { DELETE_CONFIRM, DELETE_DONE, HR_OPT_IN_HELP, HR_OPT_IN_LABEL } from "@/lib/legal";
import "./terms-gate.css";

type Consent = {
  streams_opt_in: boolean;
  no_monitor: boolean;
};

export function HrConsentPanel({ hidden = false, onConsent }: { hidden?: boolean; onConsent?: (optedIn: boolean) => void }) {
  const boxId = useId();
  const [consent, setConsent] = useState<Consent | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [pendingOff, setPendingOff] = useState(false);
  const [deleted, setDeleted] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    api
      .hrConsent()
      .then((body) => {
        if (live) setConsent({ streams_opt_in: body.streams_opt_in === true, no_monitor: body.no_monitor === true });
      })
      .catch(() => {
        if (live) setConsent({ streams_opt_in: false, no_monitor: false });
      });
    return () => {
      live = false;
    };
  }, []);

  if (hidden || !consent || consent.no_monitor) return null;

  async function save(next: boolean) {
    setError("");
    try {
      const body = await api.saveHrConsent(next);
      const opted = body.streams_opt_in === true;
      setConsent({ streams_opt_in: opted, no_monitor: body.no_monitor === true });
      onConsent?.(opted);
      setDeleted(!next);
      setConfirmDelete(false);
      setPendingOff(false);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Heart-rate details could not be saved.");
    }
  }

  async function remove() {
    setError("");
    try {
      const body = await api.deleteHrData();
      setConsent({ streams_opt_in: false, no_monitor: body.no_monitor === true });
      onConsent?.(false);
      setDeleted(true);
      setConfirmDelete(false);
      setPendingOff(false);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Heart-rate details could not be deleted.");
    }
  }

  return (
    <div className="rio-hr-consent" id="save-detailed-heart-rate">
      <label className="rio-legal-check">
        <input
          id={boxId}
          type="checkbox"
          checked={consent.streams_opt_in}
          onChange={(event) => {
            const next = event.target.checked;
            setDeleted(false);
            if (!next && consent.streams_opt_in) {
              setPendingOff(true);
              setConfirmDelete(true);
              return;
            }
            setConsent({ ...consent, streams_opt_in: next });
            void save(next);
          }}
        />
        <span>
          <label htmlFor={boxId}>{HR_OPT_IN_LABEL}</label>
        </span>
      </label>
      <p className="rio-hr-help">{HR_OPT_IN_HELP}</p>
      {confirmDelete ? (
        <div className="rio-hr-consent-confirm">
          <p>{DELETE_CONFIRM}</p>
          <div className="rio-terms-gate-actions">
            <button
              className="rio-secondary"
              type="button"
              onClick={() => {
                if (pendingOff) void save(false);
                else void remove();
              }}
            >
              Delete
            </button>
            <button
              className="rio-secondary"
              type="button"
              onClick={() => {
                setConfirmDelete(false);
                setPendingOff(false);
              }}
            >
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <button className="rio-secondary" type="button" onClick={() => setConfirmDelete(true)}>
          Delete my HR data
        </button>
      )}
      {deleted ? <p className="rio-hr-help">{DELETE_DONE}</p> : null}
      {error ? (
        <p className="rio-field-error" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}
