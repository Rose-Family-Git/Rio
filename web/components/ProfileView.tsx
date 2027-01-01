"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Footer } from "./Footer";
import { Nav } from "./Nav";
import { RequireUser } from "./RequireUser";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { STAGGER_HOLD_MS } from "@/lib/motion";
import { VIS15, profileSaveClass } from "@/lib/vis-15";
import {
  GOAL_ERROR,
  PACE_ERROR,
  canonicalEasyPace,
  cleanGoal,
  savedPaceLine,
  shownField,
} from "@/lib/profile";
import { useLoadDeadline } from "@/lib/skeleton";
import type { ProfileResponse } from "@/lib/types";
import { numericInputMode } from "@/lib/numeric-input";
import { formatInputValue } from "@/lib/formatted-input";
import { ErrorText, LoadError } from "./ErrorText";
import "./vis-15.css";
import { SaveLabel } from "./present/SaveLabel";
import {
  USUAL_LONG_HELP,
  USUAL_LONG_LABEL,
  USUAL_LONG_LOCKED,
  distanceUnits,
  formatUsualLong,
  parseUsualLong,
  usualLongNote,
  usualLongPlaceholder,
  usualLongUnitLabel,
} from "@/lib/usual-long";

type Mode = "loading" | "ready" | "error";

export function ProfileView({ embedded = false }: { embedded?: boolean }) {
  if (embedded) return <ProfileBody embedded />;
  return (
    <RequireUser title="Profile" pageClass="page-profile">
      <ProfileBody />
    </RequireUser>
  );
}

function ProfileBody({ embedded = false }: { embedded?: boolean }) {
  const { athlete, refresh } = useAuth();
  const [mode, setMode] = useState<Mode>("loading");
  const [profile, setProfile] = useState<ProfileResponse | null>(null);
  const [problem, setProblem] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [pace, setPace] = useState("");
  const [unit, setUnit] = useState<"mi" | "km">("mi");
  const [paceError, setPaceError] = useState("");
  const [paceBusy, setPaceBusy] = useState(false);
  const [goal, setGoal] = useState("");
  const [goalError, setGoalError] = useState("");
  const [goalBusy, setGoalBusy] = useState(false);
  const [usual, setUsual] = useState("");
  const [usualError, setUsualError] = useState("");
  const [seeded, setSeeded] = useState(false);
  const [arm, setArm] = useState(false);
  const [rise, setRise] = useState(false);
  const expire = useCallback(() => {
    setProblem("This account could not be opened.");
    setMode("error");
  }, []);
  useLoadDeadline(mode === "loading", expire);

  useEffect(() => {
    const key = "rio-motion-page";
    const first = window.sessionStorage.getItem(key) !== "profile";
    window.sessionStorage.setItem(key, "profile");
    if (first) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setArm(true);
    }
  }, []);

  useEffect(() => {
    if (!arm || mode === "loading") return;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setRise(true);
    const timer = window.setTimeout(() => setRise(false), STAGGER_HOLD_MS);
    return () => window.clearTimeout(timer);
  }, [arm, mode]);

  useEffect(() => {
    let live = true;
    api
      .profile()
      .then((body) => {
        if (!live) return;
        setProfile(body);
        setProblem("");
        setMode("ready");
      })
      .catch((caught) => {
        if (!live) return;
        setProfile(null);
        setProblem(caught instanceof ApiError ? caught.message : "This account could not be opened.");
        setMode("error");
      });
    return () => {
      live = false;
    };
  }, [attempt]);

  useEffect(() => {
    if (seeded) return;
    const source = profile ?? null;
    const fromAthlete = !source && mode === "error";
    if (!source && !fromAthlete) return;
    const nextPace = source?.easy_pace || String(athlete?.prefs.easy_pace || "");
    const nextUnit = source?.easy_pace_unit || String(athlete?.prefs.easy_pace_unit || "mi");
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setPace(nextPace);
    setUnit(nextUnit === "km" ? "km" : "mi");
    const savedUsual = source?.usual_long_m ?? athlete?.prefs.usual_long_m;
    const usualUnits = distanceUnits(source?.prefs?.units || athlete?.prefs.units);
    setUsual(typeof savedUsual === "number" ? formatUsualLong(savedUsual, usualUnits) : "");
    if (source?.ready) setGoal(source.shown_goal && source.shown_goal !== "—" ? source.shown_goal : "");
    setSeeded(true);
  }, [profile, athlete, mode, seeded]);

  const dateFormat = String(profile?.prefs?.date_format || athlete?.prefs.date_format || "iso");
  const compact = profile?.prefs?.compact === true || athlete?.prefs.compact === true;
  const phrase = profile?.easy_pace_phrase || "";
  const fields = profile?.fields ?? [];
  const starting = fields.filter((field) => field.label === "Current 800 time" || field.label === "Start date");
  const goalDate = fields.filter((field) => field.label === "Goal date");
  const failed = mode === "error";
  const usualUnits = distanceUnits(profile?.prefs?.units || athlete?.prefs.units);
  const usualLocked = profile?.usual_long_locked === true || profile?.ready === true;
  const parsedUsual = parseUsualLong(usual, usualUnits);
  const usualClamp = typeof parsedUsual === "number" ? usualLongNote(parsedUsual) : profile?.usual_long_note || "";

  async function savePace(event: React.FormEvent) {
    event.preventDefault();
    const cleaned = canonicalEasyPace(pace);
    if (!cleaned) {
      setPaceError(PACE_ERROR);
      return;
    }
    let usualMeters: number | null | undefined;
    if (!usualLocked) {
      const parsed = parseUsualLong(usual, usualUnits);
      if (parsed && typeof parsed === "object") {
        setUsualError(parsed.error);
        return;
      }
      usualMeters = parsed;
      setUsualError("");
    }
    setPaceBusy(true);
    setPaceError("");
    try {
      const body: Record<string, unknown> = { easy_pace: cleaned, easy_pace_unit: unit };
      if (usualMeters !== undefined) body.usual_long_m = usualMeters;
      const saved = await api.patchSettings(body);
      const nextPhrase = String(saved.prefs.easy_pace_phrase || "");
      setPace(String(saved.prefs.easy_pace || cleaned));
      setUnit(saved.prefs.easy_pace_unit === "km" ? "km" : "mi");
      setProfile((current) =>
        current
          ? {
              ...current,
              easy_pace: String(saved.prefs.easy_pace || cleaned),
              easy_pace_unit: saved.prefs.easy_pace_unit === "km" ? "km" : "mi",
              easy_pace_phrase: nextPhrase,
              usual_long_m:
                typeof saved.prefs.usual_long_m === "number" ? saved.prefs.usual_long_m : current.usual_long_m,
              usual_long_note: String(saved.prefs.usual_long_note || current.usual_long_note || ""),
            }
          : current,
      );
      await refresh();
    } catch (caught) {
      setPaceError(caught instanceof ApiError ? caught.message : "Easy pace could not be saved.");
    } finally {
      setPaceBusy(false);
    }
  }

  async function saveGoal(event: React.FormEvent) {
    event.preventDefault();
    const cleaned = cleanGoal(goal);
    if (!cleaned) {
      setGoalError(GOAL_ERROR);
      return;
    }
    setGoalBusy(true);
    setGoalError("");
    try {
      const saved = await api.saveGoal(cleaned);
      setProfile(saved);
      setGoal(saved.shown_goal && saved.shown_goal !== "—" ? saved.shown_goal : cleaned);
    } catch (caught) {
      setGoalError(caught instanceof ApiError ? caught.message : GOAL_ERROR);
    } finally {
      setGoalBusy(false);
    }
  }

  return (
    <div className={embedded ? `page-profile rio-v3 ${VIS15} rio-settings-profile` : compact ? `page-profile rio-v3 ${VIS15} is-compact` : `page-profile rio-v3 ${VIS15}`} id="toc-profile">
      {embedded ? null : <Nav />}
      <main className={rise ? "rio-stagger" : undefined}>
        {embedded ? (
          failed ? <LoadError message={problem} onRetry={() => setAttempt((value) => value + 1)} /> : null
        ) : (
        <header className="rio-hero">
          <h1>Profile</h1>
          {failed ? <LoadError message={problem} onRetry={() => setAttempt((value) => value + 1)} /> : null}
        </header>
        )}
        {mode === "loading" ? <p className="rio-wait">Loading</p> : null}
        {mode !== "loading" ? (
          <>
            {profile?.ready ? (
              <div className="rio-profile-grid">
                <section className="rio-soft-card rio-profile-card">
                  <p className="rio-k">Current 800</p>
                  <p className="rio-v">{profile.fields.find((field) => field.label === "Current 800 time")?.value || "—"}</p>
                </section>
                <section className="rio-soft-card rio-profile-card">
                  <p className="rio-k">Goal 800</p>
                  <p className="rio-v">{profile.shown_goal && profile.shown_goal !== "—" ? profile.shown_goal : profile.goal_time || "—"}</p>
                </section>
                <section className="rio-soft-card rio-profile-card">
                  <p className="rio-k">Easy pace</p>
                  <p className="rio-v">{phrase || "—"}</p>
                </section>
              </div>
            ) : null}
            <section className="rio-easy">
              <p className="rio-easy-kicker">{profile?.ready ? "Your paces" : "Start here"}</p>
              <h1>Your easy pace</h1>
              <p className="rio-easy-body">
                Easy and long runs use this pace. Enter minutes and seconds, like 7:25, and choose per mile or per
                kilometer. Quality workouts stay on your 800.
              </p>
              {phrase ? <p className="rio-easy-now">{savedPaceLine(phrase)}</p> : null}
            </section>
            {paceError ? <ErrorText>{paceError}</ErrorText> : null}
            <form className="rio-easy-form" onSubmit={savePace} noValidate>
              <label htmlFor="profile-easy-pace">
                Easy pace
                <input
                  id="profile-easy-pace"
                  value={pace}
                  placeholder="7:25"
                  inputMode={numericInputMode("clock")}
                  onChange={(event) => setPace(formatInputValue(event.target.value, "pace"))}
                />
              </label>
              <p className="rio-easy-hint">Minutes and seconds, like 7:25.</p>
              <fieldset className="rio-segments rio-unit">
                <legend>Unit</legend>
                <label>
                  <input type="radio" name="profile-easy-unit" checked={unit === "mi"} onChange={() => setUnit("mi")} />{" "}
                  per mile
                </label>
                <label>
                  <input type="radio" name="profile-easy-unit" checked={unit === "km"} onChange={() => setUnit("km")} />{" "}
                  per kilometer
                </label>
              </fieldset>
              <label htmlFor="profile-usual-long">
                {USUAL_LONG_LABEL} ({usualLongUnitLabel(usualUnits)})
                <input
                  id="profile-usual-long"
                  inputMode={numericInputMode("decimal")}
                  value={usual}
                  placeholder={usualLongPlaceholder(usualUnits)}
                  readOnly={usualLocked}
                  aria-readonly={usualLocked}
                  onChange={(event) => setUsual(formatInputValue(event.target.value, "decimal"))}
                />
              </label>
              <p className="rio-easy-hint">{USUAL_LONG_HELP}</p>
              {usualError ? <ErrorText>{usualError}</ErrorText> : null}
              {usualClamp ? <p className="rio-easy-hint">{usualClamp}</p> : null}
              <button className={profileSaveClass("pace")} type="submit" disabled={paceBusy} aria-busy={paceBusy}>
                <SaveLabel busy={paceBusy} error={paceError}>
                  Save easy pace
                </SaveLabel>
              </button>
              {usualLocked ? <p className="rio-settings-note">{USUAL_LONG_LOCKED}</p> : null}
            </form>
            {profile?.ready ? (
              <>
                <p className="rio-profile-lead">
                  These four came from Start when you built this season. Your current 800 time, the start date, and the
                  goal date stay with it. You can change your goal 800 m time here.
                </p>
                <section className="rio-soft-card rio-profile-group">
                  <p className="rio-mark-label">Starting point</p>
                  <p className="rio-soft-help">Your current 800, and the day this season began.</p>
                  <FieldList fields={starting} dateFormat={dateFormat} />
                </section>
                <section className="rio-soft-card rio-profile-race" id="profile-goal-editor">
                  <p className="rio-mark-label">The race</p>
                  <p className="rio-soft-help">
                    The day you are training toward, and the 800 time you want that day. The date stays with the
                    season.
                  </p>
                  <FieldList fields={goalDate} dateFormat={dateFormat} />
                  <form className="rio-profile-edit" onSubmit={saveGoal} noValidate>
                    <label htmlFor="profile-goal">
                      Goal 800m time
                      <input
                        id="profile-goal"
                        type="text"
                        value={goal}
                        placeholder="1:58.0"
                        inputMode={numericInputMode("clock")}
                        onChange={(event) => setGoal(formatInputValue(event.target.value, "race800"))}
                      />
                    </label>
                    <p className="rio-profile-hint">Minutes, seconds, and tenths, like 1:58.0.</p>
                    <button className={profileSaveClass("goal")} type="submit" disabled={goalBusy} aria-busy={goalBusy}>
                      <SaveLabel busy={goalBusy} error={goalError}>
                        Save
                      </SaveLabel>
                    </button>
                    <p className="rio-settings-note">
                      Saving keeps this time on your account. It does not rebuild the season.
                    </p>
                  </form>
                  {goalError ? <ErrorText>{goalError}</ErrorText> : null}
                  {profile.goal_override ? <p className="rio-settings-note">Saved for this account.</p> : null}
                </section>
              </>
            ) : null}
            {!failed && profile && !profile.ready ? (
              <>
                <p className="rio-empty">Generate a season on Start.</p>
                <p className="rio-season-prompt">
                  <Link href="/start">Generate season plan</Link>
                </p>
              </>
            ) : null}
          </>
        ) : null}
        {embedded ? null : <Footer page="profile" />}
      </main>
    </div>
  );
}

function FieldList({
  fields,
  dateFormat,
}: {
  fields: { label: string; value: string }[];
  dateFormat: string;
}) {
  return (
    <div className="rio-fields">
      {fields.map((field) => (
        <div className="rio-field" key={field.label}>
          <div className="rio-k">{field.label}</div>
          <div className="rio-v">{shownField(field.label, field.value, dateFormat)}</div>
        </div>
      ))}
    </div>
  );
}
