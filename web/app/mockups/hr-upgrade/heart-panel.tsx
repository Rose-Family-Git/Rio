"use client";

import { useState } from "react";
import {
  CURRENT_LTHR,
  CUSTOM_KARVONEN_ZONES,
  DELETE_CONFIRM,
  DELETE_DONE,
  HEART_RATE_COPY,
  HR_OPT_IN_HELP,
  HR_OPT_IN_LABEL,
  KARVONEN_ZONES,
  LTHR_HELP,
  lthrZonesFor,
  METHOD_KARVONEN,
  METHOD_LTHR,
  SAFETY_NOTE,
  SUGGESTED_LTHR,
  SWITCH_PROMPT,
  type LthrMode,
  type SuggestState,
  type ZoneRow,
} from "./data";

function ZoneTable({ zones, label }: { zones: readonly ZoneRow[]; label: string }) {
  return (
    <ul className="rio-hrm-zones" aria-label={label}>
      {zones.map((zone) => (
        <li key={zone.zone}>
          <div>
            <p className="rio-hrm-zone-name">
              Zone {zone.zone} · {zone.name}
            </p>
            <p className="rio-hrm-zone-meta">{zone.meta}</p>
          </div>
          <p>
            {zone.lowBpm}–{zone.highBpm} bpm
          </p>
        </li>
      ))}
    </ul>
  );
}

export function HeartRateMock({
  noMonitor = false,
  showOptIn = true,
  initialOptIn = false,
  initialMode = "karvonen",
  lthrOnly = false,
  customEdges = false,
  suggestion = null,
}: {
  noMonitor?: boolean;
  showOptIn?: boolean;
  initialOptIn?: boolean;
  initialMode?: LthrMode;
  lthrOnly?: boolean;
  customEdges?: boolean;
  suggestion?: SuggestState | null;
}) {
  const startLthr = suggestion === "accepted" ? String(SUGGESTED_LTHR) : initialMode === "lthr-165" ? "165" : String(CURRENT_LTHR);
  const [optIn, setOptIn] = useState(initialOptIn);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleted, setDeleted] = useState(false);
  const [mode, setMode] = useState<"karvonen" | "lthr">(initialMode === "karvonen" || initialMode === "switch" ? "karvonen" : "lthr");
  const [pendingSwitch, setPendingSwitch] = useState<"karvonen" | "lthr" | null>(initialMode === "switch" ? "lthr" : null);
  const [lthr, setLthr] = useState(startLthr);
  const [savedNote, setSavedNote] = useState("");
  const [keptCustom, setKeptCustom] = useState(customEdges || initialMode === "switch");
  const [card, setCard] = useState<SuggestState | null>(suggestion);

  const lthrNumber = Number(lthr);
  const lthrZones = Number.isFinite(lthrNumber) && lthrNumber >= 100 && lthrNumber <= 220 ? lthrZonesFor(lthrNumber) : lthrZonesFor(CURRENT_LTHR);
  const zones = mode === "lthr" ? lthrZones : keptCustom ? CUSTOM_KARVONEN_ZONES : KARVONEN_ZONES;

  function chooseMode(next: "karvonen" | "lthr") {
    if (next === mode) return;
    if (keptCustom) {
      setPendingSwitch(next);
      return;
    }
    setMode(next);
  }

  function saveLthr() {
    setSavedNote("Threshold heart rate saved in this preview only. Resting and max heart rate are not required.");
  }

  return (
    <div className="rio-hrm-panel">
      <p>{HEART_RATE_COPY}</p>
      <label className="rio-hrm-toggle">
        <input type="checkbox" checked={noMonitor} onChange={() => undefined} />
        I don&apos;t have a heart rate monitor
      </label>
      {noMonitor ? (
        <p className="rio-hrm-help">Easy and long runs keep using your easy pace.</p>
      ) : (
        <>
          <fieldset className="rio-hrm-picker">
            <legend>Zone mode</legend>
            <label>
              <input
                type="radio"
                name="zone-mode"
                checked={mode === "karvonen" && pendingSwitch !== "karvonen"}
                onChange={() => chooseMode("karvonen")}
              />
              Resting + max HR (Karvonen)
            </label>
            <label>
              <input
                type="radio"
                name="zone-mode"
                checked={mode === "lthr" || pendingSwitch === "lthr"}
                onChange={() => chooseMode("lthr")}
              />
              Threshold HR (LTHR)
            </label>
          </fieldset>
          {pendingSwitch ? (
            <div className="rio-hrm-card">
              <p>{SWITCH_PROMPT}</p>
              <div className="rio-hrm-equal">
                <button
                  type="button"
                  onClick={() => {
                    setMode(pendingSwitch);
                    setKeptCustom(false);
                    setPendingSwitch(null);
                  }}
                >
                  Switch
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setPendingSwitch(null);
                  }}
                >
                  Keep mine
                </button>
              </div>
            </div>
          ) : null}
          {mode === "karvonen" && !lthrOnly ? (
            <>
              <p className="rio-hrm-help">{METHOD_KARVONEN}</p>
              <div className="rio-hrm-field">
                <label htmlFor="hr-resting">Resting heart rate</label>
                <input id="hr-resting" type="text" defaultValue="60" autoComplete="off" />
                <p className="rio-hrm-help">Measured lying in bed when you wake up.</p>
              </div>
              <div className="rio-hrm-field">
                <label htmlFor="hr-max">Max heart rate</label>
                <input id="hr-max" type="text" defaultValue="180" autoComplete="off" />
                <p className="rio-hrm-help">The highest heart rate you can reach in a hard effort.</p>
              </div>
            </>
          ) : (
            <>
              <p className="rio-hrm-help">{METHOD_LTHR}</p>
              <div className="rio-hrm-field">
                <label htmlFor="hr-lthr">Threshold heart rate</label>
                <input
                  id="hr-lthr"
                  type="text"
                  value={lthr}
                  autoComplete="off"
                  onChange={(event) => setLthr(event.target.value)}
                />
                <p className="rio-hrm-help">{LTHR_HELP}</p>
              </div>
              <button className="rio-hrm-primary" type="button" onClick={saveLthr}>
                Save threshold heart rate
              </button>
              {savedNote ? <p className="rio-hrm-note">{savedNote}</p> : null}
            </>
          )}
          {card === "shown" ? (
            <div className="rio-hrm-card">
              <p>Your recent runs suggest your threshold heart rate may be about {SUGGESTED_LTHR} bpm.</p>
              <div className="rio-hrm-equal">
                <button
                  type="button"
                  onClick={() => {
                    setLthr(String(SUGGESTED_LTHR));
                    setCard("accepted");
                  }}
                >
                  Use {SUGGESTED_LTHR} bpm
                </button>
                <button type="button" onClick={() => setCard("kept")}>
                  Keep mine
                </button>
              </div>
              <button className="rio-hrm-secondary" type="button" onClick={() => setCard("dismissed")}>
                Close
              </button>
            </div>
          ) : null}
          {card === "accepted" ? <p className="rio-hrm-note">Threshold heart rate is now {SUGGESTED_LTHR} bpm in this preview.</p> : null}
          {card === "kept" ? <p className="rio-hrm-note">Kept {CURRENT_LTHR} bpm. A new suggestion can appear after 42 days.</p> : null}
          {card === "dismissed" ? <p className="rio-hrm-note">Suggestion closed. A new suggestion can appear after 42 days.</p> : null}
          <ZoneTable zones={zones} label="Heart rate zones" />
          {keptCustom ? <p className="rio-hrm-help">These boundaries are your edit.</p> : null}
        </>
      )}
      {showOptIn && !noMonitor ? (
        <>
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
        </>
      ) : null}
      <p className="rio-hrm-help">{SAFETY_NOTE}</p>
    </div>
  );
}
