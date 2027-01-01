"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Footer } from "./Footer";
import { Nav } from "./Nav";
import { RequireUser } from "./RequireUser";
import { ApiError, api, rememberRead } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { destinationAfterSignIn } from "@/lib/enter";
import {
  HEART_RATE_COPY,
  LTHR_HELP,
  LTHR_METHOD_SENTENCE,
  METHOD_SENTENCE,
  SAFETY_NOTE,
  SWITCH_PROMPT,
  anchorError,
  boundsError,
  formatRange,
  karvonenZones,
  lthrBoundsError,
  lthrError,
  lthrZones,
  moveEdge,
  moveLthrEdge,
  parseAnchor,
  zonesMatch,
  type ZoneDraft,
} from "@/lib/heart-rate";
import { markHeartRateSaved, needsHeartRate } from "@/lib/landing";
import { PACE_ERROR, canonicalEasyPace } from "@/lib/profile";
import type { HeartRateProfile, HeartSuggestion } from "@/lib/types";
import { numericInputMode } from "@/lib/numeric-input";
import { formatInputValue } from "@/lib/formatted-input";
import { ErrorText, LoadError } from "./ErrorText";
import "./vis-11.css";
import "./hr-04.css";
import { SaveLabel } from "./present/SaveLabel";
import { HrConsentPanel } from "./HrConsentPanel";

type Mode = "onboarding" | "settings";
type ZoneMode = "karvonen" | "lthr";

function movingToReset(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && target.dataset.resetZones === "true";
}

function methodOf(profile: HeartRateProfile): ZoneMode {
  return profile.zone_method === "lthr" || profile.method === "lthr" ? "lthr" : "karvonen";
}

function draftFrom(profile: HeartRateProfile): ZoneDraft[] | null {
  if (methodOf(profile) === "lthr") {
    if (profile.lthr == null) return null;
    if (profile.custom && profile.zones.length === 5) {
      return profile.zones.map((zone) => ({
        zone: zone.zone,
        key: zone.key,
        name: zone.name,
        lowPercent: zone.low_percent,
        highPercent: zone.high_percent,
        lowBpm: zone.low_bpm,
        highBpm: zone.high_bpm,
      }));
    }
    return lthrZones(profile.lthr);
  }
  if (profile.resting_hr == null || profile.max_hr == null) return null;
  if (profile.custom && profile.zones.length === 5) {
    return profile.zones.map((zone) => ({
      zone: zone.zone,
      key: zone.key,
      name: zone.name,
      lowPercent: zone.low_percent,
      highPercent: zone.high_percent,
      lowBpm: zone.low_bpm,
      highBpm: zone.high_bpm,
    }));
  }
  return karvonenZones(profile.resting_hr, profile.max_hr);
}

function zoneMeta(zone: ZoneDraft, mode: ZoneMode): string {
  if (mode === "lthr") {
    if (zone.zone === 1) return "Below 85% of LTHR";
    if (zone.zone === 5) return "100% of LTHR and above";
    return `${formatRange(zone.lowPercent, zone.highPercent)}% of LTHR`;
  }
  return `${formatRange(zone.lowPercent, zone.highPercent)}% of heart-rate reserve`;
}

export function HeartRateForm({ profile, mode }: { profile: HeartRateProfile; mode: Mode }) {
  const router = useRouter();
  const { athlete, refresh } = useAuth();
  const [resting, setResting] = useState(profile.resting_hr != null ? String(profile.resting_hr) : "");
  const [max, setMax] = useState(profile.max_hr != null ? String(profile.max_hr) : "");
  const [lthr, setLthr] = useState(profile.lthr != null ? String(profile.lthr) : "");
  const [zoneMode, setZoneMode] = useState<ZoneMode>(methodOf(profile));
  const [pendingSwitch, setPendingSwitch] = useState<ZoneMode | null>(null);
  const [noMonitor, setNoMonitor] = useState(profile.no_monitor);
  const [zones, setZones] = useState<ZoneDraft[] | null>(draftFrom(profile));
  const [custom, setCustom] = useState(profile.custom);
  const [suggestions, setSuggestions] = useState<HeartSuggestion[]>(profile.suggestions || []);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [optedIn, setOptedIn] = useState<boolean | null>(null);
  const [restingToday, setRestingToday] = useState("");
  const [restingNote, setRestingNote] = useState("");
  const [pace, setPace] = useState(String(athlete?.prefs.easy_pace || ""));
  const [unit, setUnit] = useState<"mi" | "km">(athlete?.prefs.easy_pace_unit === "km" ? "km" : "mi");
  const [paceError, setPaceError] = useState("");
  const savedAnchors = useRef({ resting: profile.resting_hr, max: profile.max_hr, lthr: profile.lthr ?? null });
  const saveGeneration = useRef(0);
  const zonesRef = useRef(zones);

  useEffect(() => {
    if (noMonitor) return;
    let live = true;
    api
      .hrConsent()
      .then((body) => {
        if (live) setOptedIn(body.streams_opt_in === true);
      })
      .catch(() => {
        if (live) setOptedIn(false);
      });
    const day = athlete?.today;
    if (day) {
      api
        .restingHr(day)
        .then((body) => {
          if (live && body.resting_hr != null) setRestingToday(String(body.resting_hr));
        })
        .catch(() => undefined);
    }
    return () => {
      live = false;
    };
  }, [athlete?.today, noMonitor]);

  async function saveResting() {
    const day = athlete?.today;
    if (!optedIn || !day) return;
    const text = restingToday.trim();
    if (!text) return;
    const bpm = Number(text);
    if (!Number.isInteger(bpm) || bpm < 30 || bpm > 100) {
      setRestingNote("Enter a resting heart rate between 30 and 100.");
      return;
    }
    setRestingNote("");
    try {
      const saved = await api.saveRestingHr(bpm, day);
      if (!saved.saved) setRestingNote("Saving history needs Save detailed heart-rate data.");
    } catch (caught) {
      setRestingNote(caught instanceof ApiError ? caught.message : "Heart-rate details could not be saved.");
    }
  }

  function applyProfile(saved: HeartRateProfile) {
    setNoMonitor(saved.no_monitor);
    setZoneMode(methodOf(saved));
    setPendingSwitch(null);
    if (saved.resting_hr != null) setResting(String(saved.resting_hr));
    if (saved.max_hr != null) setMax(String(saved.max_hr));
    if (saved.lthr != null) setLthr(String(saved.lthr));
    const drafted = draftFrom(saved);
    zonesRef.current = drafted;
    setZones(drafted);
    setCustom(saved.custom);
    setSuggestions(saved.suggestions || []);
    savedAnchors.current = { resting: saved.resting_hr, max: saved.max_hr, lthr: saved.lthr ?? null };
  }

  function showAnchors(nextResting: string, nextMax: string) {
    setResting(nextResting);
    setMax(nextMax);
    const problem = anchorError(parseAnchor(nextResting), parseAnchor(nextMax));
    if (problem) {
      zonesRef.current = null;
      setZones(null);
      setCustom(false);
      return;
    }
    const drafted = karvonenZones(parseAnchor(nextResting) as number, parseAnchor(nextMax) as number);
    zonesRef.current = drafted;
    setZones(drafted);
    setCustom(false);
    setError("");
  }

  function showLthr(next: string) {
    setLthr(next);
    const value = parseAnchor(next);
    const problem = lthrError(value);
    if (problem) {
      zonesRef.current = null;
      setZones(null);
      setCustom(false);
      return;
    }
    const drafted = lthrZones(value as number);
    zonesRef.current = drafted;
    setZones(drafted);
    setCustom(false);
    setError("");
  }

  async function save(patch: Record<string, unknown>): Promise<HeartRateProfile | null> {
    const generation = saveGeneration.current + 1;
    saveGeneration.current = generation;
    setBusy(true);
    setError("");
    try {
      const saved = await api.saveHeartRate(patch);
      if (generation !== saveGeneration.current) return saved;
      applyProfile(saved);
      rememberRead("/heart-rate", saved);
      markHeartRateSaved(saved);
      return saved;
    } catch (caught) {
      if (generation === saveGeneration.current) {
        setError(caught instanceof ApiError ? caught.message : "Heart rate could not be saved.");
      }
      return null;
    } finally {
      if (generation === saveGeneration.current) setBusy(false);
    }
  }

  async function commitAnchors() {
    if (mode !== "settings" || noMonitor || zoneMode !== "karvonen") return;
    const low = parseAnchor(resting);
    const high = parseAnchor(max);
    const problem = anchorError(low, high);
    if (problem) {
      setError(problem);
      return;
    }
    if (low === savedAnchors.current.resting && high === savedAnchors.current.max) return;
    await save({ resting_hr: low, max_hr: high, no_monitor: false, zone_method: "karvonen" });
  }

  async function commitLthr() {
    if (mode !== "settings" || noMonitor || zoneMode !== "lthr") return;
    const value = parseAnchor(lthr);
    const problem = lthrError(value);
    if (problem) {
      setError(problem);
      return;
    }
    if (value === savedAnchors.current.lthr && methodOf(profile) === "lthr") return;
    await save({ lthr: value, no_monitor: false, zone_method: "lthr" });
  }

  async function commitBounds() {
    const current = zonesRef.current;
    if (mode !== "settings" || !current || noMonitor) return;
    if (zoneMode === "lthr") {
      const problem = lthrBoundsError(current);
      if (problem) {
        setError(problem);
        return;
      }
      const value = parseAnchor(lthr);
      const lthrProblem = lthrError(value);
      if (lthrProblem) {
        setError(lthrProblem);
        return;
      }
      const defaults = lthrZones(value as number);
      if (zonesMatch(current, defaults)) {
        await save({ lthr: value, no_monitor: false, zone_method: "lthr", reset: true });
        return;
      }
      await save({
        lthr: value,
        no_monitor: false,
        zone_method: "lthr",
        zones: current.map((zone) => ({ zone: zone.zone, low_bpm: zone.lowBpm, high_bpm: zone.highBpm })),
      });
      return;
    }
    const problem = boundsError(current);
    if (problem) {
      setError(problem);
      return;
    }
    const low = parseAnchor(resting);
    const high = parseAnchor(max);
    const anchors = anchorError(low, high);
    if (anchors) {
      setError(anchors);
      return;
    }
    const defaults = karvonenZones(low as number, high as number);
    if (zonesMatch(current, defaults)) {
      await save({ resting_hr: low, max_hr: high, no_monitor: false, reset: true, zone_method: "karvonen" });
      return;
    }
    await save({
      resting_hr: low,
      max_hr: high,
      no_monitor: false,
      zone_method: "karvonen",
      zones: current.map((zone) => ({ zone: zone.zone, low_bpm: zone.lowBpm, high_bpm: zone.highBpm })),
    });
  }

  async function onToggle(next: boolean) {
    setNoMonitor(next);
    setError("");
    if (mode !== "settings") return;
    if (next) {
      const saved = await save({ no_monitor: true });
      if (!saved) setNoMonitor(false);
      return;
    }
    if (zoneMode === "lthr" && parseAnchor(lthr) != null) {
      const saved = await save({ no_monitor: false, zone_method: "lthr", lthr: parseAnchor(lthr) });
      if (!saved) setNoMonitor(true);
      return;
    }
    if (profile.resting_hr != null && profile.max_hr != null) {
      const saved = await save({ no_monitor: false });
      if (!saved) setNoMonitor(true);
    }
  }

  async function resetZones() {
    if (zoneMode === "lthr") {
      const value = parseAnchor(lthr);
      const problem = lthrError(value);
      if (problem) {
        setError(problem);
        return;
      }
      const defaults = lthrZones(value as number);
      zonesRef.current = defaults;
      setZones(defaults);
      setCustom(false);
      setError("");
      if (mode === "settings") {
        await save({ lthr: value, no_monitor: false, zone_method: "lthr", reset: true });
      }
      return;
    }
    const low = parseAnchor(resting);
    const high = parseAnchor(max);
    const problem = anchorError(low, high);
    if (problem) {
      setError(problem);
      return;
    }
    const defaults = karvonenZones(low as number, high as number);
    zonesRef.current = defaults;
    setZones(defaults);
    setCustom(false);
    setError("");
    if (mode === "settings") {
      await save({ resting_hr: low, max_hr: high, no_monitor: false, reset: true, zone_method: "karvonen" });
    }
  }

  async function applyMode(next: ZoneMode, replaceCustom: boolean) {
    setPendingSwitch(null);
    setZoneMode(next);
    setError("");
    if (next === "lthr") {
      const value = parseAnchor(lthr);
      if (value != null && !lthrError(value)) {
        const drafted = custom && !replaceCustom ? zonesRef.current : lthrZones(value);
        zonesRef.current = drafted;
        setZones(drafted);
        if (replaceCustom) setCustom(false);
      } else {
        zonesRef.current = null;
        setZones(null);
      }
    } else {
      const low = parseAnchor(resting);
      const high = parseAnchor(max);
      if (!anchorError(low, high)) {
        const drafted = custom && !replaceCustom ? zonesRef.current : karvonenZones(low as number, high as number);
        zonesRef.current = drafted;
        setZones(drafted);
        if (replaceCustom) setCustom(false);
      } else {
        zonesRef.current = null;
        setZones(null);
      }
    }
    if (mode !== "settings") return;
    if (next === "lthr") {
      const value = parseAnchor(lthr);
      if (value == null || lthrError(value)) return;
      await save({
        zone_method: "lthr",
        lthr: value,
        no_monitor: false,
        replace_custom: replaceCustom || undefined,
        reset: replaceCustom || undefined,
      });
      return;
    }
    const low = parseAnchor(resting);
    const high = parseAnchor(max);
    if (anchorError(low, high)) return;
    await save({
      zone_method: "karvonen",
      resting_hr: low,
      max_hr: high,
      no_monitor: false,
      replace_custom: replaceCustom || undefined,
      reset: replaceCustom || undefined,
    });
  }

  function chooseMode(next: ZoneMode) {
    if (next === zoneMode) return;
    if (custom) {
      setPendingSwitch(next);
      return;
    }
    void applyMode(next, false);
  }

  async function decide(kind: string, action: string) {
    setBusy(true);
    setError("");
    try {
      const saved = await api.decideHeartSuggestion(kind, action);
      applyProfile(saved);
      rememberRead("/heart-rate", saved);
      markHeartRateSaved(saved);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "That suggestion could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  async function finish(event: React.FormEvent) {
    event.preventDefault();
    if (mode !== "onboarding") return;
    if (noMonitor) {
      const saved = await save({ no_monitor: true });
      if (!saved) return;
    } else if (zoneMode === "lthr") {
      const value = parseAnchor(lthr);
      const problem = lthrError(value);
      if (problem) {
        setError(problem);
        return;
      }
      const saved = await save({ lthr: value, zone_method: "lthr", no_monitor: false });
      if (!saved) return;
    } else {
      const low = parseAnchor(resting);
      const high = parseAnchor(max);
      const problem = anchorError(low, high);
      if (problem) {
        setError(problem);
        return;
      }
      const saved = await save({ resting_hr: low, max_hr: high, no_monitor: false, zone_method: "karvonen" });
      if (!saved) return;
    }
    if (!athlete) return;
    await refresh();
    router.replace(await destinationAfterSignIn(athlete));
  }

  async function savePace(event: React.FormEvent) {
    event.preventDefault();
    const cleaned = canonicalEasyPace(pace);
    if (!cleaned) {
      setPaceError(PACE_ERROR);
      return;
    }
    setBusy(true);
    setPaceError("");
    try {
      const saved = await api.patchSettings({ easy_pace: cleaned, easy_pace_unit: unit });
      setPace(String(saved.prefs.easy_pace || cleaned));
      setUnit(saved.prefs.easy_pace_unit === "km" ? "km" : "mi");
      await refresh();
    } catch (caught) {
      setPaceError(caught instanceof ApiError ? caught.message : "Easy pace could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  const formClass = mode === "onboarding" ? "rio-easy-form" : "rio-hr-settings";
  const methodSentence = zoneMode === "lthr" ? LTHR_METHOD_SENTENCE : METHOD_SENTENCE;

  return (
    <div className="rio-hr">
      <form className={formClass} onSubmit={finish} noValidate>
        <label className="rio-toggle">
          <input
            id="no-hr-monitor"
            type="checkbox"
            checked={noMonitor}
            onChange={(event) => void onToggle(event.target.checked)}
          />
          I don&apos;t have a heart rate monitor
        </label>
        {noMonitor ? (
          <p className="rio-settings-note">Easy and long runs keep using your easy pace.</p>
        ) : (
          <>
            <fieldset className="rio-hr-picker">
              <legend>Zone mode</legend>
              <label>
                <input
                  type="radio"
                  name="zone-mode"
                  checked={pendingSwitch ? pendingSwitch === "karvonen" : zoneMode === "karvonen"}
                  onChange={() => chooseMode("karvonen")}
                />
                Resting + max HR (Karvonen)
              </label>
              <label>
                <input
                  type="radio"
                  name="zone-mode"
                  checked={pendingSwitch ? pendingSwitch === "lthr" : zoneMode === "lthr"}
                  onChange={() => chooseMode("lthr")}
                />
                Threshold HR (LTHR)
              </label>
            </fieldset>
            {pendingSwitch ? (
              <div className="rio-hr-card">
                <p>{SWITCH_PROMPT}</p>
                <div className="rio-hr-equal">
                  <button className="rio-secondary" type="button" onClick={() => void applyMode(pendingSwitch, true)}>
                    Switch
                  </button>
                  <button className="rio-secondary" type="button" onClick={() => setPendingSwitch(null)}>
                    Keep mine
                  </button>
                </div>
              </div>
            ) : null}
            <p className="rio-hr-method">{methodSentence}</p>
            {zoneMode === "karvonen" ? (
              <>
                <label className="rio-stack" htmlFor="resting-hr">
                  Resting heart rate
                  <input
                    id="resting-hr"
                    inputMode={numericInputMode("integer")}
                    autoComplete="off"
                    value={resting}
                    onChange={(event) => showAnchors(formatInputValue(event.target.value, "integer"), max)}
                    onBlur={() => void commitAnchors()}
                  />
                  <span className="rio-easy-hint">Measured lying in bed when you wake up.</span>
                </label>
                <label className="rio-stack" htmlFor="max-hr">
                  Max heart rate
                  <input
                    id="max-hr"
                    inputMode={numericInputMode("integer")}
                    autoComplete="off"
                    value={max}
                    onChange={(event) => showAnchors(resting, formatInputValue(event.target.value, "integer"))}
                    onBlur={() => void commitAnchors()}
                  />
                  <span className="rio-easy-hint">The highest heart rate you can reach in a hard effort.</span>
                </label>
              </>
            ) : (
              <label className="rio-stack" htmlFor="lthr">
                Threshold heart rate
                <input
                  id="lthr"
                  inputMode={numericInputMode("integer")}
                  autoComplete="off"
                  value={lthr}
                  onChange={(event) => showLthr(formatInputValue(event.target.value, "integer"))}
                  onBlur={() => void commitLthr()}
                />
                <span className="rio-easy-hint">{LTHR_HELP}</span>
              </label>
            )}
            {suggestions.map((card) => (
              <div className="rio-hr-card" key={`${card.kind}-${card.shown_at || card.suggested_bpm}`}>
                <p>{card.copy}</p>
                <div className="rio-hr-equal">
                  <button className="rio-secondary" type="button" disabled={busy} onClick={() => void decide(card.kind, "use")}>
                    {card.use_label || `Use ${card.suggested_bpm} bpm`}
                  </button>
                  <button className="rio-secondary" type="button" disabled={busy} onClick={() => void decide(card.kind, "keep")}>
                    Keep mine
                  </button>
                </div>
                <button
                  className="rio-secondary rio-hr-dismiss"
                  type="button"
                  disabled={busy}
                  onClick={() => void decide(card.kind, "dismiss")}
                >
                  Close
                </button>
              </div>
            ))}
            {zones ? (
              <>
                <ul className="rio-zone-list" aria-label="Heart rate zones">
                  {zones.map((zone) => (
                    <li key={zone.zone}>
                      <div>
                        <p className="rio-zone-name">
                          Zone {zone.zone} · {zone.name}
                        </p>
                        <p className="rio-zone-meta">{zoneMeta(zone, zoneMode)}</p>
                      </div>
                      <p className="rio-zone-bpm">{formatRange(zone.lowBpm, zone.highBpm)} bpm</p>
                    </li>
                  ))}
                </ul>
                {custom ? <p className="rio-settings-note">These boundaries are your edit.</p> : null}
              </>
            ) : null}
            {mode === "settings" && zones ? (
              <details className="rio-zone-adjust">
                <summary>Adjust zone boundaries</summary>
                <div className="rio-zone-edit">
                  {zones.map((zone, index) => (
                    <fieldset key={zone.zone}>
                      <legend>Zone {zone.zone}</legend>
                      <label>
                        Low
                        <input
                          aria-label={`Zone ${zone.zone} low`}
                          inputMode={numericInputMode("integer")}
                          value={zone.lowBpm}
                          onChange={(event) => {
                            const typed = formatInputValue(event.target.value, "integer");
                            if (typed.trim() === "") return;
                            const bpm = Math.round(Number(typed));
                            if (!Number.isFinite(bpm)) return;
                            const mover = zoneMode === "lthr" ? moveLthrEdge : moveEdge;
                            const next = zonesRef.current ? mover(zonesRef.current, index, "low", bpm) : zonesRef.current;
                            zonesRef.current = next;
                            setZones(next);
                            setCustom(true);
                          }}
                          onBlur={(event) => {
                            if (movingToReset(event.relatedTarget)) return;
                            void commitBounds();
                          }}
                        />
                      </label>
                      <label>
                        High
                        <input
                          aria-label={`Zone ${zone.zone} high`}
                          inputMode={numericInputMode("integer")}
                          value={zone.highBpm}
                          onChange={(event) => {
                            const typed = formatInputValue(event.target.value, "integer");
                            if (typed.trim() === "") return;
                            const bpm = Math.round(Number(typed));
                            if (!Number.isFinite(bpm)) return;
                            const mover = zoneMode === "lthr" ? moveLthrEdge : moveEdge;
                            const next = zonesRef.current ? mover(zonesRef.current, index, "high", bpm) : zonesRef.current;
                            zonesRef.current = next;
                            setZones(next);
                            setCustom(true);
                          }}
                          onBlur={(event) => {
                            if (movingToReset(event.relatedTarget)) return;
                            void commitBounds();
                          }}
                        />
                      </label>
                    </fieldset>
                  ))}
                </div>
                <button className="rio-settings-button" type="button" data-reset-zones="true" onClick={() => void resetZones()}>
                  {zoneMode === "lthr" ? "Reset to LTHR defaults" : "Reset to Karvonen defaults"}
                </button>
              </details>
            ) : null}
          </>
        )}
        <p className="rio-hr-safety">{SAFETY_NOTE}</p>
        {error ? <ErrorText>{error}</ErrorText> : null}
        {mode === "onboarding" ? (
          <button className="rio-primary" type="submit" disabled={busy} aria-busy={busy}>
            <SaveLabel busy={busy} error={error}>
              {noMonitor ? "Continue" : "Save heart rate"}
            </SaveLabel>
          </button>
        ) : null}
      </form>
      {noMonitor ? null : <HrConsentPanel onConsent={setOptedIn} />}
      {noMonitor || optedIn == null ? null : (
        <section className="rio-hr-resting">
          <label htmlFor="resting-hr-today">Resting heart rate today (optional)</label>
          {optedIn ? (
            <input
              id="resting-hr-today"
              inputMode={numericInputMode("integer")}
              value={restingToday}
              onChange={(event) => setRestingToday(formatInputValue(event.target.value, "integer"))}
              onBlur={() => void saveResting()}
            />
          ) : (
            <p className="rio-hr-hint">
              Saving history needs <a href="#save-detailed-heart-rate">Save detailed heart-rate data</a>.
            </p>
          )}
          {restingNote ? <p className="rio-hr-hint">{restingNote}</p> : null}
        </section>
      )}
      {mode === "settings" && noMonitor ? (
        <form className="rio-easy-form" onSubmit={savePace} noValidate>
          <label htmlFor="settings-easy-pace">Easy pace</label>
          <input
            id="settings-easy-pace"
            placeholder="7:25"
            value={pace}
            inputMode={numericInputMode("clock")}
            onChange={(event) => setPace(formatInputValue(event.target.value, "pace"))}
          />
          <p className="rio-easy-hint">Minutes and seconds, like 7:25.</p>
          <fieldset>
            <legend>Unit</legend>
            <label>
              <input type="radio" name="settings-hr-unit" checked={unit === "mi"} onChange={() => setUnit("mi")} /> per mile
            </label>
            <label>
              <input type="radio" name="settings-hr-unit" checked={unit === "km"} onChange={() => setUnit("km")} /> per kilometer
            </label>
          </fieldset>
          {paceError ? <ErrorText>{paceError}</ErrorText> : null}
          <button className="rio-primary" type="submit" disabled={busy}>
            Save easy pace
          </button>
        </form>
      ) : null}
    </div>
  );
}

export function HeartRateSettings() {
  const [profile, setProfile] = useState<HeartRateProfile | null>(null);
  const [note, setNote] = useState("");

  useEffect(() => {
    let live = true;
    api
      .heartRate()
      .then((body) => {
        if (live) setProfile(body);
      })
      .catch(() => {
        if (live) setNote("Heart rate could not be loaded.");
      });
    return () => {
      live = false;
    };
  }, []);

  return (
    <>
      {note ? <p className="rio-settings-note">{note}</p> : null}
      {!profile && !note ? <p className="rio-wait">Loading</p> : null}
      {profile ? <HeartRateForm profile={profile} mode="settings" /> : null}
    </>
  );
}

function HeartRateStepBody() {
  const router = useRouter();
  const { athlete } = useAuth();
  const [profile, setProfile] = useState<HeartRateProfile | null>(null);
  const [problem, setProblem] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let live = true;
    api
      .heartRate()
      .then((body) => {
        if (live) setProfile(body);
      })
      .catch((caught) => {
        if (!live) return;
        setProblem(caught instanceof ApiError ? caught.message : "Heart rate could not be loaded.");
      });
    return () => {
      live = false;
    };
  }, [attempt]);

  useEffect(() => {
    if (!profile || !athlete || needsHeartRate(profile)) return;
    let live = true;
    void destinationAfterSignIn(athlete).then((path) => {
      if (live) router.replace(path);
    });
    return () => {
      live = false;
    };
  }, [profile, athlete, router]);

  return (
    <div className="page-plain page-heart rio-v3 rio-vis11">
      <Nav />
      <main>
        <header className="rio-hero">
          <h1>Heart rate</h1>
        </header>
        <section className="rio-easy">
          <p>{HEART_RATE_COPY}</p>
        </section>
        {problem ? <LoadError message={problem} onRetry={() => setAttempt((value) => value + 1)} /> : null}
        {!profile && !problem ? <p className="rio-wait">Loading</p> : null}
        {profile && needsHeartRate(profile) ? <HeartRateForm profile={profile} mode="onboarding" /> : null}
        <Footer page="heart-rate" />
      </main>
    </div>
  );
}

export function HeartRateStep() {
  return (
    <RequireUser>
      <HeartRateStepBody />
    </RequireUser>
  );
}
