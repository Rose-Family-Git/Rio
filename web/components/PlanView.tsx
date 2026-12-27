"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { AddRaceDialog } from "./AddEvent";
import { Expander } from "./Expander";
import { RaceTimeForm } from "./RaceTimeForm";
import { HeartPace } from "./HeartPace";
import { Footer, PhotoCredit } from "./Footer";
import { Nav } from "./Nav";
import { PreviewBanner } from "./PreviewBanner";
import { RecapLines, recapPhase } from "./RecapLines";
import { RecapMore } from "./RecapMore";
import { StretchLink } from "./StretchLink";
import { SkeletonBlocks } from "./PageSkeleton";
import { RequireUser } from "./RequireUser";
import { ApiError, api, isSignedOut, previewing, termsRequired } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  canAddRace,
  canPlaceRace,
  goalRaceDate,
  raceBody,
  raceOnDate,
  raceTimeOpen,
  readRaces,
  storedRaceTime,
  type StoredRace,
} from "@/lib/calendar-race";
import { gapLineFromAdjustment, keepBody, keepOffered, raceAdjustBody } from "@/lib/race-vs-plan";
import { PHASE_PLAIN } from "@/lib/glossary";
import { useLoadDeadline } from "@/lib/skeleton";
import {
  PLAN_SECTIONS,
  PLAN_VIEWS,
  activityNotice,
  addDays,
  bikeLine,
  goalLine,
  zoneClock,
  zoneRows,
  daysLabel,
  displayDistance,
  distancesFromRows,
  extrasBetween,
  formatDate,
  isPlanSection,
  isPlanView,
  lengthText,
  linkError,
  markLabel,
  movingWeekLine,
  movingWeekOf,
  monthKey,
  monthTitle,
  paceStatusLine,
  paceStatusTone,
  phaseLengthLabel,
  phaseLine,
  phaseSpans,
  plainReasonLines,
  seasonWeekLabel,
  recapView,
  reviewLine,
  statusLabel,
  weekLogLabel,
  weekContaining,
  weekOption,
  weekSpan,
  weekSunday,
  weekdayName,
  planSectionFromQuery,
  type PlanSectionName,
  type PlanViewName,
} from "@/lib/plan";
import { planConnectCard } from "@/lib/activity-source";
import { useActivitySource } from "@/lib/use-activity-source";
import type { ActivitiesResponse, BikeWeek, CurrentSeason, PlanDay, PlanResponse, PlanSession } from "@/lib/types";
import { weekDates } from "@/lib/athlete-coach";
import { ErrorText, LoadError } from "./ErrorText";
import "./vis-12.css";
import { PurposeTag } from "./PurposeTag";
import { WhyLines } from "./WhyLines";
import {
  AthleteCoachProvider,
  CoachDayLabels,
  CoachFrom,
  CoachNotice,
  MainRaceProposal,
  ShareFooter,
  WeekStrip,
  coachValue,
  useAthleteTeam,
} from "./AthleteCoach";

const VIEW_KEY = "rio_plan_last";
const SECTION_KEY = "rio_plan_section";

function sameSeason(
  open: CurrentSeason["inputs"] | undefined,
  shown: CurrentSeason["inputs"],
): boolean {
  if (!open) return false;
  return (
    open.current_time === shown.current_time &&
    open.start_date === shown.start_date &&
    open.goal_time === shown.goal_time &&
    open.goal_date === shown.goal_date
  );
}

function namedSeason(params: URLSearchParams) {
  const current_time = params.get("current_time") || "";
  const start_date = params.get("start_date") || "";
  const goal_time = params.get("goal_time") || "";
  const goal_date = params.get("goal_date") || "";
  if (!current_time || !start_date || !goal_time || !goal_date) return undefined;
  return { current_time, start_date, goal_time, goal_date };
}
const CAL_DOW = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

type Mode = "loading" | "ready" | "missing" | "bad" | "error";

export function PlanView() {
  return (
    <RequireUser title="Plan" variant="calendar" pageClass="page-plan">
      <PlanBody />
    </RequireUser>
  );
}

function PlanBody() {
  const { status } = useAuth();
  const statusRef = useRef(status);
  useEffect(() => {
    statusRef.current = status;
  }, [status]);
  const [mode, setMode] = useState<Mode>("loading");
  const [plan, setPlan] = useState<PlanResponse | null>(null);
  const [season, setSeason] = useState<CurrentSeason | null>(null);
  const [activities, setActivities] = useState<ActivitiesResponse | null>(null);
  const [pace, setPace] = useState("No runs yet");
  const [problem, setProblem] = useState("");
  const [activityNote, setActivityNote] = useState("");
  const [view, setView] = useState<PlanViewName>("Calendar");
  const [section, setSection] = useState<PlanSectionName>("Calendar");
  const [rise, setRise] = useState(false);
  const [picked, setPicked] = useState<number | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [recapOn, setRecapOn] = useState(false);
  const team = useAthleteTeam(mode === "ready");
  const expire = useCallback(() => {
    setProblem("Plan could not be loaded.");
    setMode("error");
  }, []);
  useLoadDeadline(mode === "loading", expire);

  async function load(month?: string) {
    const params = typeof window === "undefined" ? new URLSearchParams() : new URLSearchParams(window.location.search);
    if (params.get("preview") === "test") window.sessionStorage.setItem("rio_test_preview", "1");
    const link = linkError(params);
    const named = previewing() ? undefined : namedSeason(params);
    let runsNote = "";
    const activityPromise = api.activities().then(
      (body) => body,
      (caught: unknown) => {
        if (!(caught instanceof ApiError && caught.status === 404)) {
          runsNote = "Runs could not be loaded. Try Refresh in a moment.";
        }
        return null;
      },
    );
    try {
      const [planBody, seasonBody, activityBody] = await Promise.all([
        api.plan(month, named),
        previewing() ? Promise.resolve(null) : api.currentSeason(),
        activityPromise,
      ]);
      setActivityNote(runsNote);
      setPlan(planBody);
      setSeason(
        seasonBody || planBody.actuals
          ? {
              today: seasonBody?.today || planBody.prefs.today || "",
              inputs: planBody.inputs,
              actuals: planBody.actuals ?? seasonBody?.actuals,
              marks: planBody.marks,
              digest: planBody.digest,
              plan: seasonBody?.plan,
            }
          : null,
      );
      setActivities(activityBody);
      setPace(planBody.pace_status || "No runs yet");
      if (named && !sameSeason(named, planBody.inputs)) {
        setPlan(null);
        setSeason(null);
        setProblem("That season could not be opened.");
        setMode("error");
        return;
      }
      setRecapOn(sameSeason(seasonBody?.inputs, planBody.inputs));
      setProblem(link);
      setMode("ready");
    } catch (caught) {
      if (isSignedOut(caught) && statusRef.current !== "in") return;
      if (termsRequired(caught)) return;
      const message = caught instanceof ApiError ? caught.message : "Plan could not be loaded.";
      if (caught instanceof ApiError && caught.status === 404) {
        setProblem(link);
        setMode("missing");
        return;
      }
      if (caught instanceof ApiError && caught.status === 400 && /no weeks|no dates/i.test(message)) {
        setProblem("");
        setMode("bad");
        return;
      }
      setProblem(message);
      setMode("error");
    }
  }

  useEffect(() => {
    const stored = window.sessionStorage.getItem(VIEW_KEY);
    if (isPlanView(stored)) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setView(stored);
    }
    const asked = planSectionFromQuery(new URLSearchParams(window.location.search).get("view"));
    const storedSection = window.sessionStorage.getItem(SECTION_KEY);
    if (asked) {
      setSection(asked);
      window.sessionStorage.setItem(SECTION_KEY, asked);
    } else if (isPlanSection(storedSection)) {
      setSection(storedSection);
    }
    const motion = window.sessionStorage.getItem("rio-motion-page");
    if (motion !== "plan") setRise(true);
    window.sessionStorage.setItem("rio-motion-page", "plan");
    setMode("loading");
    void load();
  }, [attempt]);

  function chooseView(next: PlanViewName) {
    setView(next);
    window.sessionStorage.setItem(VIEW_KEY, next);
    setSection("Calendar");
    window.sessionStorage.setItem(SECTION_KEY, "Calendar");
  }

  function chooseSection(next: PlanSectionName) {
    setSection(next);
    window.sessionStorage.setItem(SECTION_KEY, next);
  }

  const title = plan && mode === "ready" ? lengthText(plan.weeks.length) : "Plan";
  const range =
    plan && mode === "ready"
      ? `${formatDate(plan.inputs.start_date, plan.prefs.date_format || "iso")} — ${formatDate(plan.inputs.goal_date, plan.prefs.date_format || "iso")}`
      : "";

  const compact = plan?.prefs.compact === true;
  const coach = coachValue(
    team.team,
    season?.plan?.races,
    plan?.prefs.today || season?.today || "",
    team.logged,
    team.busy,
    team.note,
    team.problem,
    team.accept,
    team.keep,
    team.complete,
  );
  return (
    <AthleteCoachProvider value={coach}>
    <div className={compact ? "page-plan rio-v3 rio-vis12 is-compact" : "page-plan rio-v3 rio-vis12"}>
      <Nav active="Plan" />
      <main className={rise ? "rio-stagger" : undefined}>
        {plan?.preview?.active || previewing() ? <PreviewBanner banner={plan?.preview?.banner} /> : null}
        <header className="rio-plan-hero">
          <h1>{title}</h1>
          {range ? <p className="rio-range">{range}</p> : null}
          {mode === "ready" && plan ? (
            <p className="rio-hero-goal">
              Goal {plan.inputs.goal_time}
              <Link className="rio-edit-goal" href="/profile#profile-goal">
                Edit goal
              </Link>
              <Link className="rio-plan-guide" href="/guide">
                Guide
              </Link>
            </p>
          ) : null}
          {problem && mode !== "error" ? <ErrorText>{problem}</ErrorText> : null}
          {mode === "ready" && plan ? (
            <div className="rio-hero-chips">
              <p className={`rio-pace-pill is-${paceStatusTone(pace)}`}>{paceStatusLine(pace)}</p>
              <StretchLink
                today={plan.prefs.today || ""}
                session={plan.sessions.find((item) => item.date === (plan.prefs.today || "")) ?? null}
                sessions={plan.sessions}
              />
            </div>
          ) : null}
          <PhotoCredit onPhoto href="https://www.pexels.com/@jan-van-der-wolf-11680885/">
            Photo by Jan van der Wolf on Pexels
          </PhotoCredit>
        </header>
        {mode === "loading" ? <SkeletonBlocks variant="calendar" /> : null}
        {mode === "error" ? (
          problem === "That season could not be opened." ? (
            <div className="rio-load-error">
              <ErrorText>{problem}</ErrorText>
              <Link href="/past-seasons">Past seasons</Link>
            </div>
          ) : (
            <LoadError message={problem || "Plan could not be loaded."} onRetry={() => setAttempt((value) => value + 1)} />
          )
        ) : null}
        {mode === "missing" && !problem ? (
          <p className="rio-season-prompt">
            <Link href="/start">Generate season plan</Link>
          </p>
        ) : null}
        {mode === "bad" ? <p className="rio-empty">—</p> : null}
        {mode === "ready" && plan ? (
          <PlanReady
            plan={plan}
            season={season}
            activities={activities}
            activityNote={activityNote}
            view={view}
            section={section}
            picked={picked}
            recapOn={recapOn}
            onView={chooseView}
            onSection={chooseSection}
            onMonth={(month) => load(month)}
            onWeek={setPicked}
            onIgnored={() => setAttempt((value) => value + 1)}
          />
        ) : null}
        <ShareFooter />
        <Footer page="plan" />
      </main>
    </div>
    </AthleteCoachProvider>
  );
}

function PlanReady({
  plan,
  season,
  activities,
  activityNote,
  view,
  section,
  picked,
  recapOn,
  onView,
  onSection,
  onMonth,
  onWeek,
  onIgnored,
}: {
  plan: PlanResponse;
  season: CurrentSeason | null;
  activities: ActivitiesResponse | null;
  activityNote: string;
  view: PlanViewName;
  section: PlanSectionName;
  picked: number | null;
  recapOn: boolean;
  onView: (view: PlanViewName) => void;
  onSection: (section: PlanSectionName) => void;
  onMonth: (month: string) => void | Promise<void>;
  onWeek: (week: number) => void;
  onIgnored: () => void;
}) {
  const format = plan.prefs.date_format || "iso";
  const showIds = plan.prefs.show_ids === true;
  const units = plan.prefs.units || "miles";
  const today = plan.prefs.today || "";
  const length = plan.weeks.length;
  const current = plan.weeks.find((row) => row.status === "current");
  const spans = phaseSpans(plan.weeks);
  const currentSpan = spans.find((span) => span.currentWeek != null) ?? null;
  const line = current ? phaseLine(current.phase) : "";
  const lengthText = currentSpan ? phaseLengthLabel(currentSpan.weeks.length) : "";
  const seasonText = current ? seasonWeekLabel(current.week) : "";
  const [openPhase, setOpenPhase] = useState("");
  const openSpan = spans.find((span) => span.key === openPhase) ?? null;
  const emptyWeeks = plan.weeks.every((row) => row.meters === 0);
  const selected = picked && picked >= 1 && picked <= length ? picked : weekContaining(plan.inputs.start_date, length, today);
  const distances = distancesFromRows(activities?.rows || []);
  const sunday = weekSunday(plan.inputs.start_date, selected);
  const saturday = addDays(sunday, 6);
  const [bike, setBike] = useState<BikeWeek | null>(null);
  const [adding, setAdding] = useState<string | null>(null);
  const [pickingRace, setPickingRace] = useState(false);
  const [movingId, setMovingId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [raceProblem, setRaceProblem] = useState("");
  const [timeProblem, setTimeProblem] = useState("");
  const [gap, setGap] = useState("");
  const [keep, setKeep] = useState(false);
  const races = readRaces(season?.plan?.races);
  const writable = !previewing() && plan.preview?.active !== true;
  const raceDate = goalRaceDate(plan.sessions, plan.inputs.goal_date);
  const showTime = writable && raceDate != null && raceTimeOpen(today, raceDate);
  const savedTime = raceDate ? storedRaceTime(season?.actuals, raceDate) || "" : "";
  useEffect(() => {
    let live = true;
    api
      .bikeWeek(sunday, saturday)
      .then((body) => {
        if (live) setBike(body);
      })
      .catch(() => {
        if (live) setBike(null);
      });
    return () => {
      live = false;
    };
  }, [sunday, saturday]);
  const recap = recapView({
    week: selected,
    sessions: plan.sessions,
    actuals: season?.actuals || {},
    marks: plan.marks || {},
    distances,
    bikeDates: bike?.tracked ? bike.dates : [],
  });
  const ridden =
    bike?.tracked === true
      ? bikeLine({
          minutes: bike.minutes,
          meters: bike.distance_m,
          zone2Seconds: bike.zone2_seconds,
          zoneSeconds: bike.zone_seconds,
          units,
        })
      : null;

  async function reload() {
    await onMonth(plan.month);
  }

  async function saveRace(meters: number, name: string) {
    if (!adding) return;
    const body = raceBody(meters, name);
    if ("error" in body) {
      setRaceProblem(body.error);
      return;
    }
    setBusy(true);
    setRaceProblem("");
    try {
      await api.addRace({ date: adding, ...body }, plan.digest);
      setAdding(null);
      await reload();
    } catch (caught) {
      setRaceProblem(caught instanceof ApiError ? caught.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  }

  async function placeRace(date: string) {
    if (!movingId) return;
    setBusy(true);
    setRaceProblem("");
    try {
      await api.moveRace(movingId, date, plan.digest);
      setMovingId(null);
      await reload();
    } catch (caught) {
      setRaceProblem(caught instanceof ApiError ? caught.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  }

  async function removeRace(id: string) {
    setBusy(true);
    setRaceProblem("");
    try {
      await api.deleteRace(id, plan.digest);
      setMovingId(null);
      await reload();
    } catch (caught) {
      setRaceProblem(caught instanceof ApiError ? caught.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  }

  async function saveTime(time: string, splits: string[] | null) {
    if (!raceDate) return;
    setBusy(true);
    setTimeProblem("");
    try {
      if (splits) {
        const saved = await api.saveRaceAdjustment(raceAdjustBody(raceDate, time, splits), plan.digest);
        setGap(gapLineFromAdjustment(saved));
        setKeep(keepOffered(saved));
      } else {
        await api.saveRaceTime({ date: raceDate, time }, plan.digest);
        setGap("");
        setKeep(false);
      }
      await reload();
    } catch (caught) {
      setTimeProblem(caught instanceof ApiError ? caught.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  }

  async function keepPlan() {
    setBusy(true);
    setTimeProblem("");
    try {
      const saved = await api.saveRaceAdjustment(keepBody(), plan.digest);
      setGap(gapLineFromAdjustment(saved));
      setKeep(keepOffered(saved));
      await reload();
    } catch (caught) {
      setTimeProblem(caught instanceof ApiError ? caught.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="rio-segments rio-plan-sections" role="tablist" aria-label="Plan section">
        {PLAN_SECTIONS.map((name) => (
          <button
            key={name}
            type="button"
            role="tab"
            id={`rio-plan-section-${name.toLowerCase()}`}
            aria-selected={section === name}
            aria-controls={`rio-plan-panel-${name.toLowerCase()}`}
            className={section === name ? "is-selected" : undefined}
            onClick={() => onSection(name)}
          >
            {name}
          </button>
        ))}
      </div>
      {section === "Phases" ? (
        <section className="rio-card rio-card-tight" id="rio-plan-panel-phases" role="tabpanel" aria-labelledby="rio-plan-section-phases">
          <p className="rio-mark-label">Phases</p>
          {line ? <p className="rio-phase-now-line">{line}</p> : null}
          {lengthText || seasonText ? (
            <p className="rio-phase-facts">
              {lengthText ? <span>{lengthText}</span> : null}
              {seasonText ? <span>{seasonText}</span> : null}
            </p>
          ) : null}
          <div className="rio-phase-bar" role="group" aria-label="Season phases">
            {spans.map((span) => {
              const open = openPhase === span.key;
              const weeks = span.weeks.length;
              const spanLine = phaseLine(span.phase);
              const spanLength = phaseLengthLabel(weeks);
              const spoken = [spanLine, spanLength, span.currentWeek != null ? seasonWeekLabel(span.currentWeek) : ""]
                .filter(Boolean)
                .join(". ");
              return (
                <button
                  key={span.key}
                  type="button"
                  className={
                    span.currentWeek != null
                      ? "rio-phase rio-phase-now is-now"
                      : current && span.weeks[span.weeks.length - 1] < current.week
                        ? "rio-phase is-past"
                        : "rio-phase"
                  }
                  data-phase={span.phase}
                  aria-expanded={open}
                  aria-controls={openPhase ? "rio-phase-panel" : undefined}
                  aria-label={spoken}
                  onClick={() => setOpenPhase((key) => (key === span.key ? "" : span.key))}
                >
                  <span className="rio-phase-label">{spanLine}</span>
                  {spanLength ? <span className="rio-phase-mark">{spanLength}</span> : null}
                </button>
              );
            })}
          </div>
          {openSpan ? (
            <div id="rio-phase-panel" className="rio-phase-detail" role="region" aria-label={phaseLine(openSpan.phase) || openSpan.name}>
              <p className="rio-phase-heading">{phaseLine(openSpan.phase) || openSpan.name}</p>
              <p className="rio-phase-facts">
                <span>{phaseLengthLabel(openSpan.weeks.length)}</span>
                {openSpan.weeks.length ? (
                  <span>
                    {openSpan.weeks.length === 1
                      ? `Weeks ${openSpan.weeks[0]}`
                      : `Weeks ${openSpan.weeks[0]}-${openSpan.weeks[openSpan.weeks.length - 1]}`}
                  </span>
                ) : null}
                {openSpan.currentWeek != null ? <span>{seasonWeekLabel(openSpan.currentWeek)}</span> : null}
              </p>
              {PHASE_PLAIN[Number(openSpan.phase)] ? (
                <p className="rio-phase-plain">{PHASE_PLAIN[Number(openSpan.phase)]}</p>
              ) : null}
              <ul className="rio-phase-week-list">
                {openSpan.weeks.map((week) => (
                  <li key={week} className={week === openSpan.currentWeek ? "is-current" : undefined}>
                    <button
                      type="button"
                      onClick={() => {
                        onWeek(week);
                        onView("This week");
                        requestAnimationFrame(() => {
                          const view = document.querySelector(".rio-plan-view");
                          view?.scrollIntoView({ block: "start" });
                          const heading = view?.querySelector("#rio-week-heading");
                          if (heading instanceof HTMLElement) heading.focus({ preventScroll: true });
                        });
                      }}
                    >
                      <span>{weekOption(plan.inputs.start_date, week, format)}</span>
                      {week === openSpan.currentWeek ? <span className="rio-phase-this">Now</span> : null}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {recapOn ? <RecapLines part="block" phase={recapPhase(openSpan?.phase ?? current?.phase)} /> : null}
        </section>
      ) : null}
      {section === "Weeks" ? (
        <div className="rio-plan-main" id="rio-plan-panel-weeks" role="tabpanel" aria-labelledby="rio-plan-section-weeks">
          {recapOn ? (
            <RecapLines
              part="season"
              weeksLayout="compact"
              weeks={plan.weeks}
              weekFallback={
                <WeekProgressList plan={plan} units={units} emptyWeeks={emptyWeeks} />
              }
            />
          ) : (
            <WeekProgressList plan={plan} units={units} emptyWeeks={emptyWeeks} />
          )}
        </div>
      ) : null}
      {section === "Calendar" ? (
      <div className="rio-plan-main" id="rio-plan-panel-calendar" role="tabpanel" aria-labelledby="rio-plan-section-calendar">
      {showTime && raceDate ? (
        <RaceTimeForm
          key={`${raceDate}:${savedTime}`}
          date={raceDate}
          stored={savedTime}
          busy={busy}
          problem={timeProblem}
          gap={gap}
          keep={keep}
          onSave={(time, splits) => void saveTime(time, splits)}
          onKeep={() => void keepPlan()}
        />
      ) : null}
      <fieldset className="rio-plan-view-switch">
        <legend className="rio-sr">Plan view</legend>
        {PLAN_VIEWS.map((name) => (
          <label key={name} className={view === name ? "is-selected" : undefined}>
            <input type="radio" name="plan-view" value={name} checked={view === name} onChange={() => onView(name)} />
            {name === "Calendar" ? "Month" : name}
          </label>
        ))}
      </fieldset>
      {writable && view === "Calendar" ? (
        <div className="rio-plan-race-bar">
          {pickingRace ? (
            <>
              <p className="rio-note">Pick a day for this race.</p>
              <button type="button" className="rio-secondary" onClick={() => setPickingRace(false)}>
                Cancel
              </button>
            </>
          ) : (
            <button
              type="button"
              className="rio-secondary"
              onClick={() => {
                setRaceProblem("");
                setMovingId(null);
                setPickingRace(true);
              }}
            >
              Add race
            </button>
          )}
        </div>
      ) : null}
      <CoachNotice />
      <MainRaceProposal onReload={onIgnored} />
      <CoachFrom
        dates={
          view === "Full season"
            ? null
            : view === "This week"
              ? weekDates(weekSunday(plan.inputs.start_date, selected))
              : plan.calendar.flat().filter((cell) => cell.in_month).map((cell) => cell.date)
        }
      />
      <div key={view} className="rio-plan-view">
        {view === "Calendar" ? (
          <Calendar
            plan={plan}
            onMonth={onMonth}
            races={races}
            writable={writable}
            movingId={movingId}
            busy={busy}
            picking={pickingRace}
            problem={adding ? "" : raceProblem}
            onAdd={(date) => {
              setRaceProblem("");
              setMovingId(null);
              setPickingRace(false);
              setAdding(date);
            }}
            onMove={(id) => {
              setRaceProblem("");
              setAdding(null);
              setMovingId(id);
            }}
            onDelete={(id) => void removeRace(id)}
            onPlace={(date) => void placeRace(date)}
            onCancelMove={() => setMovingId(null)}
            onCancelPick={() => setPickingRace(false)}
          />
        ) : null}
        {view === "This week" ? (
          <ThisWeek
            plan={plan}
            week={selected}
            format={format}
            recap={recap}
            bikeText={ridden}
            goal={goalLine({
              current: plan.inputs.current_time,
              goal: plan.inputs.goal_time,
              goalDate: plan.inputs.goal_date,
              today,
            })}
            zones={zoneRows(plan.zone_weeks?.[String(selected)])}
            zoneNote={plan.zone_week_notes?.[String(selected)]}
            hrHint={plan.hr_hint?.copy}
            units={units}
            activities={activities}
            activityNote={activityNote}
            showIds={showIds}
            onWeek={onWeek}
            onIgnored={onIgnored}
          />
        ) : null}
        {view === "Full season" ? (
          <>
            {recapOn ? <RecapLines part="season" /> : null}
            <FullSeason plan={plan} format={format} showIds={showIds} onIgnored={onIgnored} />
          </>
        ) : null}
      </div>
      {adding ? (
        <AddRaceDialog
          date={adding}
          busy={busy}
          problem={raceProblem}
          onClose={() => {
            setAdding(null);
            setRaceProblem("");
          }}
          onSave={(meters, name) => void saveRace(meters, name)}
        />
      ) : null}
      </div>
      ) : null}
    </>
  );
}

function Calendar({
  plan,
  onMonth,
  races,
  writable,
  movingId,
  busy,
  picking,
  problem,
  onAdd,
  onMove,
  onDelete,
  onPlace,
  onCancelMove,
  onCancelPick,
}: {
  plan: PlanResponse;
  onMonth: (month: string) => void;
  races: StoredRace[];
  writable: boolean;
  movingId: string | null;
  busy: boolean;
  picking: boolean;
  problem: string;
  onAdd: (date: string) => void;
  onMove: (id: string) => void;
  onDelete: (id: string) => void;
  onPlace: (date: string) => void;
  onCancelMove: () => void;
  onCancelPick: () => void;
}) {
  const sectionRef = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!picking) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onCancelPick();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [picking, onCancelPick]);
  return (
    <section ref={sectionRef}>
      <h2 className="rio-section">{plan.month_title}</h2>
      <div className="rio-pick">
        <label htmlFor="plan-month">Month</label>
        <select
          id="plan-month"
          value={plan.month}
          onChange={(event) => {
            const next = event.target.value;
            const node = sectionRef.current;
            if (node) {
              node.classList.remove("is-next", "is-prev");
              node.classList.add(next > plan.month ? "is-next" : "is-prev");
            }
            onMonth(next);
          }}
        >
          {plan.months.map((iso) => (
            <option key={iso} value={monthKey(iso)}>
              {monthTitle(iso)}
            </option>
          ))}
        </select>
      </div>
      {movingId ? (
        <p className="rio-note">
          Pick another day for this race.{" "}
          <button type="button" className="rio-secondary" onClick={onCancelMove}>
            Cancel
          </button>
        </p>
      ) : null}
      <ErrorText>{problem}</ErrorText>
      <div className="rio-cal">
        {CAL_DOW.map((name) => (
          <div key={name} className="rio-cal-dow">
            {name}
          </div>
        ))}
        {plan.calendar.flat().map((cell) => (
          <CalCell
            key={`${cell.date}:${cell.in_month ? "in" : "out"}`}
            cell={cell}
            races={races}
            goalDate={plan.inputs.goal_date}
            writable={writable}
            movingId={movingId}
            busy={busy}
            picking={picking}
            onAdd={onAdd}
            onMove={onMove}
            onDelete={onDelete}
            onPlace={onPlace}
          />
        ))}
      </div>
    </section>
  );
}

function CalCell({
  cell,
  races,
  goalDate,
  writable,
  movingId,
  busy,
  picking,
  onAdd,
  onMove,
  onDelete,
  onPlace,
}: {
  cell: PlanDay;
  races: StoredRace[];
  goalDate: string;
  writable: boolean;
  movingId: string | null;
  busy: boolean;
  picking: boolean;
  onAdd: (date: string) => void;
  onMove: (id: string) => void;
  onDelete: (id: string) => void;
  onPlace: (date: string) => void;
}) {
  const classes = ["rio-cal-day"];
  if (!cell.in_month) classes.push("rio-cal-out");
  else if (cell.template_id) classes.push("rio-cal-session");
  else classes.push("rio-cal-quiet");
  if (cell.today && cell.in_month) classes.push("rio-cal-today");
  const label = cell.label || "";
  if (/long/i.test(label)) classes.push("is-long");
  else if (/easy/i.test(label)) classes.push("is-easy");
  else if (/speed/i.test(label)) classes.push("is-speed");
  const body = (
    <>
      <div className="rio-cal-num">{cell.in_month ? cell.day : ""}</div>
      {cell.in_month ? " " : null}
      <div className="rio-cal-label">{cell.in_month ? label : ""}</div>
      {cell.in_month && !cell.template_id ? <div className="rio-rest">Rest</div> : null}
    </>
  );
  if (!cell.in_month || !cell.date) {
    return (
      <div className={classes.join(" ")} data-date={cell.in_month ? cell.date : undefined}>
        {body}
      </div>
    );
  }
  const name = cell.template_id ? `${cell.day}${label ? ` ${label}` : ""}, ${cell.date}` : `${cell.day} Rest day, ${cell.date}`;
  const eligible = picking && canAddRace({ date: cell.date, inMonth: true, templateId: cell.template_id || "" }, races, goalDate);
  const link = eligible ? (
    <button
      type="button"
      className={classes.join(" ")}
      aria-label={`Add race on ${cell.date}`}
      data-date={cell.date}
      data-today={cell.today ? "true" : "false"}
      disabled={busy}
      onClick={() => onAdd(cell.date)}
    >
      {body}
    </button>
  ) : (
    <Link
      className={classes.join(" ")}
      href={`/session?date=${cell.date}`}
      aria-label={name}
      data-date={cell.date}
      data-today={cell.today ? "true" : "false"}
    >
      {body}
    </Link>
  );
  const actions = cellActions({
    date: cell.date,
    templateId: cell.template_id || "",
    races,
    goalDate,
    writable,
    movingId,
    busy,
    onMove,
    onDelete,
    onPlace,
  });
  if (!actions) return link;
  return (
    <div className="rio-cal-slot">
      {link}
      <div className="rio-cal-actions">{actions}</div>
    </div>
  );
}

function cellActions({
  date,
  templateId,
  races,
  goalDate,
  writable,
  movingId,
  busy,
  onMove,
  onDelete,
  onPlace,
}: {
  date: string;
  templateId: string;
  races: StoredRace[];
  goalDate: string;
  writable: boolean;
  movingId: string | null;
  busy: boolean;
  onMove: (id: string) => void;
  onDelete: (id: string) => void;
  onPlace: (date: string) => void;
}) {
  if (!writable) return null;
  const day = { date, inMonth: true, templateId };
  const stored = raceOnDate(races, date);
  const moving = movingId ? races.find((race) => race.id === movingId) || null : null;
  if (moving && canPlaceRace(day, races, goalDate, moving.date)) {
    return (
      <button type="button" className="rio-cal-action" aria-label={`Place race on ${date}`} disabled={busy} onClick={() => onPlace(date)}>
        Place race
      </button>
    );
  }
  if (stored && (!moving || moving.id === stored.id)) {
    return (
      <>
        {moving ? null : (
          <button
            type="button"
            className="rio-cal-action"
            aria-label={`Move race on ${date}`}
            disabled={busy}
            onClick={() => onMove(stored.id)}
          >
            Move race
          </button>
        )}
        <button
          type="button"
          className="rio-cal-action"
          aria-label={`Delete race on ${date}`}
          disabled={busy}
          onClick={() => onDelete(stored.id)}
        >
          Delete race
        </button>
      </>
    );
  }
  return null;
}

function WeekReviewLines({ plan, week }: { plan: PlanResponse; week: number }) {
  const review = plan.week_reviews?.[String(week)];
  const wentWell = reviewLine(review, "went_well");
  const toWatch = reviewLine(review, "to_watch");
  if (wentWell == null && toWatch == null) return null;
  return (
    <>
      {wentWell != null ? (
        <div className="rio-field">
          <dt>Went well</dt>
          <dd>{wentWell}</dd>
        </div>
      ) : null}
      {toWatch != null ? (
        <div className="rio-field">
          <dt>To watch</dt>
          <dd>{toWatch}</dd>
        </div>
      ) : null}
    </>
  );
}

function ThisWeek({
  plan,
  week,
  format,
  recap,
  bikeText,
  goal,
  zones,
  zoneNote,
  hrHint,
  units,
  activities,
  activityNote,
  showIds,
  onWeek,
  onIgnored,
}: {
  plan: PlanResponse;
  week: number;
  format: string;
  recap: { completed: string; marks: string; volume: string; next: string; raceTime: string | null };
  bikeText: string | null;
  goal: string;
  zones: { zone: number; name?: string; seconds: number }[] | null;
  zoneNote?: string;
  hrHint?: string;
  units: string;
  activities: ActivitiesResponse | null;
  activityNote: string;
  showIds: boolean;
  onWeek: (week: number) => void;
  onIgnored: () => void;
}) {
  const days = daysFor(plan, week);
  const phase = phaseOf(plan, week);
  const line = phaseLine(phase);
  const phaseWeeks = plan.weeks.filter((row) => row.phase === phase).length;
  const sunday = weekSunday(plan.inputs.start_date, week);
  const extras = extrasBetween(activities?.all || [], sunday, addDays(sunday, 6));
  const applied = plan.marks[String(week)];
  return (
    <section className="rio-this-week">
      <header className="rio-hero rio-hero-week">
        <h2 id="rio-week-heading" tabIndex={-1}>
          {seasonWeekLabel(week)}
        </h2>
        {line ? <p className="rio-phase-now-line">{line}</p> : null}
        {line && phaseLengthLabel(phaseWeeks) ? (
          <p className="rio-phase-facts">
            <span>{phaseLengthLabel(phaseWeeks)}</span>
          </p>
        ) : null}
        <p className="rio-range">{weekSpan(plan.inputs.start_date, week, format)}</p>
        <MovedWeek days={days} />
      </header>
      <WeekStrip start={plan.inputs.start_date} week={week} sessions={plan.sessions} />
      <div className="rio-pick">
        <label htmlFor="plan-week">Week</label>
        <select id="plan-week" value={String(week)} onChange={(event) => onWeek(Number(event.target.value))}>
          {plan.weeks.map((row) => (
            <option key={row.week} value={row.week}>
              {weekOption(plan.inputs.start_date, row.week, format)}
            </option>
          ))}
        </select>
      </div>
      <ActivityNotice notice={activities?.notice} fallback={activityNote} />
      <section className="rio-recap">
        <p className="rio-mark-label">Recap</p>
        <dl>
          <div className="rio-field">
            <dt>Sessions done</dt>
            <dd>{recap.completed}</dd>
          </div>
          {recap.raceTime ? (
            <div className="rio-field">
              <dt>Race time</dt>
              <dd data-testid="recap-race-time">{recap.raceTime}</dd>
            </div>
          ) : null}
          <div className="rio-field">
            <dt>Marks</dt>
            <dd>{recap.marks}</dd>
          </div>
          <WeekReviewLines plan={plan} week={week} />
          <div className="rio-field">
            <dt>Distance</dt>
            <dd>{displayDistance(recap.volume, units)}</dd>
          </div>
          {bikeText ? (
            <div className="rio-field">
              <dt>Bike</dt>
              <dd>{bikeText}</dd>
            </div>
          ) : null}
          {zones ? (
            <div className="rio-field">
              <dt>Time in zone</dt>
              <dd>
                {zones.map((row) => (
                  <span key={row.zone}>
                    Zone {row.zone}
                    {row.name ? ` ${row.name}` : ""} · {zoneClock(row.seconds)}
                  </span>
                ))}
              </dd>
            </div>
          ) : null}
          {zoneNote ? <p className="rio-hr-fallback">{zoneNote}</p> : null}
          {hrHint ? <p className="rio-hr-hint">{hrHint}</p> : null}
          <RecapMore start={weekSunday(plan.inputs.start_date, week)} end={addDays(weekSunday(plan.inputs.start_date, week), 6)} />
          <div className="rio-field">
            <dt>Goal</dt>
            <dd>{goal}</dd>
          </div>
          <div className="rio-field">
            <dt>Next week</dt>
            <dd>{recap.next}</dd>
          </div>
        </dl>
      </section>
      {days.length === 0 ? <p className="rio-empty">—</p> : days.map((session) => (
        <DayCard key={session.date} session={session} detail={matchedDetail(activities, session.date)} showIds={showIds} />
      ))}
      {extras.length > 0 ? (
        <div className="rio-extras">
          <p className="rio-mark-label">Extra sessions</p>
          {extras.map((row) => (
            <ExtraCard key={row.id || row.date} row={row} format={format} />
          ))}
        </div>
      ) : null}
      {applied ? (
        <div className="rio-week-mark">
          <p className="rio-mark-label">Mark</p>
          <p className="rio-week-meta">{markLabel(applied)}</p>
          <IgnoreMark week={week} plan={plan} onIgnored={onIgnored} />
        </div>
      ) : null}
    </section>
  );
}

function FullSeason({
  plan,
  format,
  showIds,
  onIgnored,
}: {
  plan: PlanResponse;
  format: string;
  showIds: boolean;
  onIgnored: () => void;
}) {
  return (
    <section>
      <h2 className="rio-section">Full season</h2>
      {plan.weeks.map((row) => {
        const days = daysFor(plan, row.week);
        const applied = plan.marks[String(row.week)];
        return (
          <article key={row.week} className="rio-week">
            <Expander
              className="rio-season-week"
              defaultOpen={row.status === "current"}
              title={
                <div className="rio-season-week-title">
                  <h3 className="rio-week-title">
                    <span className="rio-week-num">{seasonWeekLabel(row.week)}</span>
                    <span className="rio-week-phase">{phaseLine(row.phase) || `Phase ${row.phase}`}</span>
                  </h3>
                  {applied ? <p className="rio-week-meta">{markLabel(applied)}</p> : null}
                  <MovedWeek days={days} />
                </div>
              }
            >
              {days.length === 0 ? (
                <p className="rio-empty">—</p>
              ) : (
                <>
                  <div className="rio-days">
                    {days.map((session, index) => (
                      <DayRow key={session.date} session={session} first={index === 0} format={format} showIds={showIds} />
                    ))}
                  </div>
                  <Expander className="rio-reasons-box" title="Reasons">
                    {days.map((session) => {
                      const lines = plainReasonLines(session.reason_codes);
                      return (
                        <div key={session.date}>
                          <p className="rio-reason-day">
                            {session.day_of_week} {session.shown_date || formatDate(session.date, format)}
                          </p>
                          {lines.length ? lines.map((line, index) => (
                            <p key={`${session.date}-${index}`} className="rio-reason">
                              {line}
                            </p>
                          )) : (
                            <p className="rio-empty">—</p>
                          )}
                        </div>
                      );
                    })}
                  </Expander>
                </>
              )}
              {applied ? <IgnoreMark week={row.week} plan={plan} onIgnored={onIgnored} /> : null}
            </Expander>
          </article>
        );
      })}
    </section>
  );
}

function DayCard({ session, detail, showIds }: { session: PlanSession; detail: string; showIds: boolean }) {
  const work = session.label || "—";
  const name = `${session.day_of_week || "Day"} ${session.date}. ${work}`;
  const templateId = (session.template_id || "").trim();
  const card = (
    <div className="rio-daycard">
      <div className="rio-daycard-dow">{session.day_of_week}</div>
      <div className="rio-daycard-date">{session.shown_date || session.date}</div>
      <PurposeTag purpose={session.purpose} />
      <WhyLines why={session.why_today} pace={session.pace_why} codes={session.reason_codes} />
      <CoachDayLabels templateId={session.template_id} date={session.date} codes={session.reason_codes} />
      <div className="rio-daycard-work">{work}</div>
      {showIds && templateId ? <div className="rio-template-id rio-daycard-id">{templateId}</div> : null}
      <PaceLines session={session} />
      <div className="rio-daycard-target">{session.target || "—"}</div>
      {detail ? <div className="rio-daycard-actual">{detail}</div> : null}
    </div>
  );
  if (!session.template_id || !session.date) return card;
  return (
    <Link className="rio-hit" href={`/session?date=${session.date}`} aria-label={name}>
      {card}
    </Link>
  );
}

function DayRow({
  session,
  first,
  format,
  showIds,
}: {
  session: PlanSession;
  first: boolean;
  format: string;
  showIds: boolean;
}) {
  const work = session.label || "—";
  const status = statusLabel(session.reason_codes);
  const name = `${session.day_of_week || "Day"} ${session.date}. ${work}`;
  const templateId = (session.template_id || "").trim();
  const row = (
    <div className={first ? "rio-day" : "rio-day rio-day-next"}>
      <div className="rio-when">
        <div className="rio-dow">{session.day_of_week}</div>
        <div className="rio-date">{session.shown_date || formatDate(session.date, format)}</div>
      </div>
      <div className="rio-work">
        <PurposeTag purpose={session.purpose} />
        <WhyLines why={session.why_today} pace={session.pace_why} codes={session.reason_codes} />
        <CoachDayLabels templateId={session.template_id} date={session.date} codes={session.reason_codes} />
        <div className="rio-name">{work}</div>
        {showIds && templateId ? <div className="rio-template-id">{templateId}</div> : null}
        <PaceLines session={session} />
        <div className="rio-target">{session.target || "—"}</div>
      </div>
      {status ? <div className="rio-status">{status}</div> : null}
    </div>
  );
  if (!session.template_id || !session.date) return row;
  return (
    <Link className="rio-hit" href={`/session?date=${session.date}`} aria-label={name}>
      {row}
    </Link>
  );
}

function ExtraCard({
  row,
  format,
}: {
  row: { date?: string; name?: string; id?: string; shown_date?: string; attribution?: string };
  format: string;
}) {
  const day = row.date || "";
  const name = (row.name || "").trim() || "Activity";
  const weekday = weekdayName(day) || "Extra";
  const card = (
    <div className="rio-daycard">
      <div className="rio-daycard-dow">{weekday}</div>
      <div className="rio-daycard-date">{row.shown_date || formatDate(day, format)}</div>
      <div className="rio-daycard-work">{name}</div>
      {row.attribution ? <div className="rio-daycard-attribution">{row.attribution}</div> : null}
    </div>
  );
  if (!row.id) return card;
  const label = row.attribution ? `${weekday} ${day}. ${name}. ${row.attribution}` : `${weekday} ${day}. ${name}`;
  return (
    <Link className="rio-hit" href={`/session?activity=${encodeURIComponent(row.id)}`} aria-label={label}>
      {card}
    </Link>
  );
}

function PaceLines({ session }: { session: PlanSession }) {
  const prescription = session.prescription;
  if (!prescription?.line && !prescription?.tolerance && !prescription?.block) return null;
  return (
    <div className="rio-pace">
      {prescription.line ? <p className="rio-pace-line">{prescription.line}</p> : null}
      {prescription.tolerance ? <p className="rio-pace-range">Target range {prescription.tolerance}</p> : null}
      {prescription.block ? <p className="rio-pace-block">Block {prescription.block}</p> : null}
      <HeartPace heart={prescription.heart} />
    </div>
  );
}

function ConnectCard({ label, note }: { label: string; note: string }) {
  return (
    <div className="rio-card rio-card-tight">
      <p className="rio-mark-label">{label}</p>
      <p className="rio-note">{note}</p>
      <p className="rio-season-prompt">
        <Link href="/settings">Open Settings</Link>
      </p>
    </div>
  );
}

function ActivityNotice({ notice, fallback }: { notice: string | null | undefined; fallback: string }) {
  const { showIntervals, intervalsConnected } = useActivitySource();
  const kind = activityNotice(notice);
  if (showIntervals) {
    if (!intervalsConnected && kind !== "failed" && !fallback) {
      const card = planConnectCard(true);
      return <ConnectCard label={card.label} note={card.note} />;
    }
    if (kind === "failed" || fallback) {
      return (
        <div className="rio-card rio-card-tight">
          <p className="rio-note">Runs could not be loaded. Try Refresh in a moment.</p>
        </div>
      );
    }
    return null;
  }
  if (kind === "missing") {
    const card = planConnectCard(false);
    return <ConnectCard label={card.label} note={card.note} />;
  }
  if (kind === "failed" || fallback) {
    return (
      <div className="rio-card rio-card-tight">
        <p className="rio-note">Runs could not be loaded. Try Refresh in a moment.</p>
      </div>
    );
  }
  return null;
}

function WeekProgressList({
  plan,
  units,
  emptyWeeks,
}: {
  plan: PlanResponse;
  units: string;
  emptyWeeks: boolean;
}) {
  return (
    <>
      {emptyWeeks ? (
        <p className="rio-note">No runs logged yet. A week shows distance after a workout is saved.</p>
      ) : null}
      <div className="rio-progress-list rio-week-compact-list">
        {plan.weeks.map((row) => (
          <WeekProgressRow key={row.week} plan={plan} row={row} units={units} />
        ))}
      </div>
    </>
  );
}

function WeekProgressRow({
  plan,
  row,
  units,
}: {
  plan: PlanResponse;
  row: PlanResponse["weeks"][number];
  units: string;
}) {
  const current = row.status === "current";
  const [open, setOpen] = useState(current);
  const panelId = `rio-progress-week-${row.week}`;
  const phase = phaseLine(row.phase) || `Phase ${row.phase}`;
  return (
    <div key={row.week} className={`rio-progress rio-progress-${row.status || "open"} rio-week-compact`} data-week={row.week}>
      <button
        type="button"
        className="rio-week-compact-toggle"
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        onClick={() => setOpen((value) => !value)}
      >
        <span className="rio-week-compact-name">{seasonWeekLabel(row.week)}</span>
        <span className="rio-week-compact-phase">{phase}</span>
        {current ? <span className="rio-phase-this">Now</span> : null}
        <span className="rio-week-compact-status">{weekLogLabel(row.meters, row.volume, units, row.status)}</span>
        <span className={open ? "rio-chevron is-open" : "rio-chevron"} aria-hidden="true" />
      </button>
      {open ? (
        <div className="rio-week-compact-body" id={panelId}>
          <div className="rio-progress-status">{row.status || "—"}</div>
          <div className="rio-progress-days">{daysLabel(row.days_remaining)}</div>
          <MovedWeek days={daysFor(plan, row.week)} />
        </div>
      ) : null}
    </div>
  );
}

function MovedWeek({ days }: { days: PlanSession[] }) {
  const week = movingWeekOf(days);
  if (week == null) return null;
  return <p className="rio-week-meta">{movingWeekLine(week)}</p>;
}

function IgnoreMark({
  week,
  plan,
  onIgnored,
}: {
  week: number;
  plan: PlanResponse;
  onIgnored: () => void;
}) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  if (previewing()) return null;
  if ((plan.ignored_weeks || []).includes(week)) {
    return <p className="rio-week-meta">This mark is ignored.</p>;
  }
  return (
    <>
      <button
        type="button"
        className="rio-secondary"
        disabled={pending}
        onClick={() => {
          setPending(true);
          setError("");
          void api
            .ignoreMark(week, plan.digest)
            .then(() => onIgnored())
            .catch((caught: unknown) => {
              setPending(false);
              setError(caught instanceof ApiError ? caught.message : "That mark could not be ignored.");
            });
        }}
      >
        Ignore this mark
      </button>
      {error ? <ErrorText>{error}</ErrorText> : null}
    </>
  );
}

function daysFor(plan: PlanResponse, week: number): PlanSession[] {
  return plan.sessions
    .filter((session) => session.week_number === week)
    .slice()
    .sort((a, b) => a.date.localeCompare(b.date));
}

function phaseOf(plan: PlanResponse, week: number): string {
  return plan.weeks.find((row) => row.week === week)?.phase || "—";
}

function matchedDetail(activities: ActivitiesResponse | null, date: string): string {
  const row = activities?.rows.find((item) => item.date === date);
  if (!row) return "";
  const parts: string[] = [];
  if (row.work && row.work !== "—") parts.push(row.work);
  if (row.hr && row.hr !== "—") parts.push(row.hr);
  if (row.attribution) parts.push(row.attribution);
  return parts.join(" · ");
}
