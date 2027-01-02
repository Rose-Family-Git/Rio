"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Footer, PhotoCredit } from "./Footer";
import { PageSkeleton } from "./PageSkeleton";
import { Nav } from "./Nav";
import { RequireUser } from "./RequireUser";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { rememberLanding } from "@/lib/landing";
import { takePreviewCarry, type PreviewPayload } from "@/lib/preview-800";
import {
  homeQuery,
  linkFromParams,
  planHasScore,
  sameSeason,
  startFormDefaults,
  startShouldGoHome,
  suggestedSeasonDates,
  type SeasonInputs,
} from "@/lib/start-form";
import { commitRaceTime } from "@/lib/time-mask";
import { numericInputMode } from "@/lib/numeric-input";
import { formatInputValue } from "@/lib/formatted-input";
import { readStartTime } from "@/lib/time-parse";
import type { CurrentSeason } from "@/lib/types";
import {
  USUAL_LONG_HELP,
  USUAL_LONG_LABEL,
  distanceUnits,
  formatUsualLong,
  parseUsualLong,
  usualLongNote,
  usualLongPlaceholder,
  usualLongUnitLabel,
  type DistanceUnits,
} from "@/lib/usual-long";
import { WEEKLY_KM_HELP, WEEKLY_KM_LABEL, parseWeeklyKm, weeklyKmPlaceholder } from "@/lib/weekly-km";
import { ErrorText } from "./ErrorText";
import "./vis-11.css";

const SCORE = "season plan has a score";

export function StartForm() {
  return (
    <RequireUser>
      <StartBody />
    </RequireUser>
  );
}

function StartBody() {
  const { athlete } = useAuth();
  const router = useRouter();
  const [season, setSeason] = useState<CurrentSeason | null | undefined>(undefined);
  const [link, setLink] = useState<SeasonInputs | null | undefined>(undefined);
  const [suggestion, setSuggestion] = useState<{ startDate: string; goalDate: string } | null>(null);
  const [fresh, setFresh] = useState(false);
  const [preview, setPreview] = useState<PreviewPayload | null | undefined>(undefined);

  useEffect(() => {
    // The four inputs live in the URL. They are read once, the way a shared link arrives.
    const params = new URLSearchParams(window.location.search);
    const found = linkFromParams(params);
    // Preview values stay in sessionStorage, never the URL. Always clear the key on /start.
    const carried = takePreviewCarry(window.sessionStorage);
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLink(found);
    setSuggestion(found ? null : suggestedSeasonDates(params));
    setFresh(params.get("new") === "1");
    setPreview(found ? null : carried);
    void api.currentSeason().then(setSeason).catch(() => setSeason(null));
  }, []);

  const today = athlete?.today;
  const differs = link != null && link !== undefined && !sameSeason(season?.inputs, link);
  const goHome = startShouldGoHome(season?.inputs?.goal_date, today, differs, fresh, suggestion != null);

  useEffect(() => {
    if (!today || season === undefined || link === undefined) return;
    const active = Boolean(season?.inputs?.goal_date && season.inputs.goal_date >= today);
    rememberLanding(active ? "/home" : "/start");
    if (goHome) router.replace("/home");
  }, [today, season, link, goHome, router]);

  if (!athlete?.today || season === undefined || link === undefined || preview === undefined || goHome) {
    return <PageSkeleton title="Start" pageClass="page-start" />;
  }

  const behavior = athlete.prefs.start_date === "sunday" ? "sunday" : "today";
  const different = link != null && !sameSeason(season?.inputs, link);

  return (
    <div className="page-start rio-vis11">
      <Nav />
      <main>
        {different && link ? <DifferentSeason link={link} /> : null}
        <StartFields
          key={`${athlete.today}|${behavior}|${athlete.prefs.usual_long_m ?? ""}|${athlete.prefs.units ?? ""}|${suggestion?.startDate ?? ""}|${suggestion?.goalDate ?? ""}`}
          today={athlete.today}
          behavior={behavior}
          units={distanceUnits(athlete.prefs.units)}
          usualMeters={typeof athlete.prefs.usual_long_m === "number" ? athlete.prefs.usual_long_m : null}
          suggested={suggestion}
          preview={preview}
        />
        <PhotoCredit onPhoto>Photo by Bohdan Hyrovych on Pexels</PhotoCredit>
        <Footer onPhoto page="start" />
      </main>
    </div>
  );
}

function DifferentSeason({ link }: { link: SeasonInputs }) {
  const router = useRouter();
  const { refresh } = useAuth();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function adopt() {
    const currentRead = readStartTime(link.current_time, "current_time");
    const goalRead = readStartTime(link.goal_time, "goal_time");
    if ("error" in currentRead) {
      setError(currentRead.error);
      return;
    }
    if ("error" in goalRead) {
      setError(goalRead.error);
      return;
    }
    setBusy(true);
    setError("");
    try {
      const saved = await api.createSeason({
        ...link,
        current_time: currentRead.text,
        goal_time: goalRead.text,
      });
      if (planHasScore(saved)) {
        setError(SCORE);
        return;
      }
      await refresh();
      const inputs = saved.inputs || link;
      router.push(`/home?${homeQuery(inputs, false)}`);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "This account could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="rio-link-note">
      <p>This link names a different season. Your saved season was left as it is.</p>
      {error ? <ErrorText>{error}</ErrorText> : null}
      <button type="button" className="rio-secondary" onClick={() => void adopt()} disabled={busy}>
        Use this season
      </button>
    </section>
  );
}

function StartFields({
  today,
  behavior,
  units,
  usualMeters,
  suggested,
  preview,
}: {
  today: string;
  behavior: string;
  units: DistanceUnits;
  usualMeters: number | null;
  suggested: { startDate: string; goalDate: string } | null;
  preview: PreviewPayload | null;
}) {
  const router = useRouter();
  const { refresh } = useAuth();
  const defaults = startFormDefaults(today, behavior);
  const [currentTime, setCurrentTime] = useState(preview?.current ?? defaults.currentTime);
  const [startDate, setStartDate] = useState(suggested?.startDate ?? defaults.startDate);
  const [goalTime, setGoalTime] = useState(preview?.goal ?? defaults.goalTime);
  const [goalDate, setGoalDate] = useState(preview?.raceDate ?? suggested?.goalDate ?? defaults.goalDate);
  const [usual, setUsual] = useState(usualMeters == null ? "" : formatUsualLong(usualMeters, units));
  const [weekly, setWeekly] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    const current = commitRaceTime(currentTime.trim());
    const goal = commitRaceTime(goalTime.trim());
    setCurrentTime(current);
    setGoalTime(goal);
    const currentRead = readStartTime(current, "current_time");
    const goalRead = readStartTime(goal, "goal_time");
    if ("error" in currentRead) {
      setError(currentRead.error);
      return;
    }
    if ("error" in goalRead) {
      setError(goalRead.error);
      return;
    }
    const parsedUsual = parseUsualLong(usual, units);
    if (parsedUsual && typeof parsedUsual === "object") {
      setError(parsedUsual.error);
      return;
    }
    const parsedWeekly = parseWeeklyKm(weekly, units);
    if (parsedWeekly && typeof parsedWeekly === "object") {
      setError(parsedWeekly.error);
      return;
    }
    const submitted: SeasonInputs & { usual_long_m: number | null; weekly_km?: number } = {
      current_time: currentRead.text,
      start_date: startDate.trim(),
      goal_time: goalRead.text,
      goal_date: goalDate.trim(),
      usual_long_m: parsedUsual,
    };
    if (typeof parsedWeekly === "number") submitted.weekly_km = parsedWeekly;
    setBusy(true);
    setError("");
    try {
      const saved = await api.createSeason(submitted);
      if (planHasScore(saved)) {
        setError(SCORE);
        return;
      }
      await refresh();
      const inputs = saved.inputs || submitted;
      router.push(`/home?${homeQuery(inputs, true)}`);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  }

  const parsedPreview = parseUsualLong(usual, units);
  const clampNote = typeof parsedPreview === "number" ? usualLongNote(parsedPreview) : "";

  return (
    <section className="rio-goal-card">
      <header className="rio-hero rio-start-hero">
        <h1>Start</h1>
        <p className="rio-range">Your 800 m time today, the day you start, the time you want, and the race date.</p>
      </header>
      {error ? <ErrorText>{error}</ErrorText> : null}
      <form onSubmit={onSubmit} noValidate>
        <div className="rio-start-grid">
          <Field
            id="current-time"
            label="Your 800 m time today"
            help="Your best recent 800 m, as m:ss.cc, like 2:02.00. A rough guess is fine."
          >
            <input
              id="current-time"
              placeholder="2:02.00"
              inputMode={numericInputMode("clock")}
              value={currentTime}
              autoComplete="off"
              aria-describedby="current-time-help"
              onChange={(event) => setCurrentTime(formatInputValue(event.target.value, "race800"))}
              onBlur={() => setCurrentTime((value) => commitRaceTime(value))}
            />
          </Field>
          <Field
            id="start-date"
            label="Start date"
            help={
              <>
                The day this season starts.{" "}
                <Link href={goalDate && /^\d{4}-\d{2}-\d{2}$/.test(goalDate) ? `/when-to-start?race=${goalDate}` : "/when-to-start"}>
                  When to start your 800 season
                </Link>
              </>
            }
          >
            <input
              id="start-date"
              type="date"
              value={startDate}
              autoComplete="off"
              aria-describedby="start-date-help"
              onChange={(event) => setStartDate(event.target.value)}
              onClick={openDatePicker}
            />
          </Field>
          <Field
            id="goal-time"
            label="800 m time you're aiming for"
            help="The race time you want on your goal date. Same m:ss.cc format, like 1:58.00."
          >
            <input
              id="goal-time"
              placeholder="1:58.00"
              inputMode={numericInputMode("clock")}
              value={goalTime}
              autoComplete="off"
              aria-describedby="goal-time-help"
              onChange={(event) => setGoalTime(formatInputValue(event.target.value, "race800"))}
              onBlur={() => setGoalTime((value) => commitRaceTime(value))}
            />
          </Field>
          <Field id="goal-date" label="Goal date" help="The day of the race.">
            <input
              id="goal-date"
              type="date"
              value={goalDate}
              autoComplete="off"
              aria-describedby="goal-date-help"
              onChange={(event) => setGoalDate(event.target.value)}
              onClick={openDatePicker}
            />
          </Field>
          <Field
            id="weekly-km"
            label={`${WEEKLY_KM_LABEL} (${usualLongUnitLabel(units)})`}
            help={WEEKLY_KM_HELP}
          >
            <input
              id="weekly-km"
              placeholder={weeklyKmPlaceholder(units)}
              inputMode={numericInputMode("decimal")}
              value={weekly}
              autoComplete="off"
              aria-describedby="weekly-km-help"
              onChange={(event) => setWeekly(formatInputValue(event.target.value, "decimal"))}
            />
          </Field>
          <Field
            id="usual-long"
            label={`${USUAL_LONG_LABEL} (${usualLongUnitLabel(units)})`}
            help={USUAL_LONG_HELP}
          >
            <input
              id="usual-long"
              placeholder={usualLongPlaceholder(units)}
              inputMode={numericInputMode("decimal")}
              value={usual}
              autoComplete="off"
              aria-describedby="usual-long-help"
              onChange={(event) => setUsual(formatInputValue(event.target.value, "decimal"))}
            />
          </Field>
        </div>
        {clampNote ? <p className="rio-field-help">{clampNote}</p> : null}
        <button className="rio-primary" type="submit" disabled={busy}>
          Generate season plan
        </button>
      </form>
    </section>
  );
}

function openDatePicker(event: { currentTarget: HTMLInputElement }) {
  const input = event.currentTarget;
  if (typeof input.showPicker !== "function") return;
  try {
    input.showPicker();
  } catch {
    /* Unsupported, already open, or not allowed from this focus. */
  }
}

function Field({ id, label, help, children }: { id: string; label: string; help: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="rio-start-field">
      <label htmlFor={id}>{label}</label>
      {children}
      <p className="rio-field-help" id={`${id}-help`}>
        {help}
      </p>
    </div>
  );
}
