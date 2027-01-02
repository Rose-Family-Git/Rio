"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { BikeCard } from "./BikeSwap";
import { CoreDay } from "./CoreDay";
import { Disclosure } from "./Disclosure";
import { VisualCheck } from "./VisualCheck";
import { Expander } from "./Expander";
import { FoamDay } from "./FoamDay";
import { InjuryDay } from "./InjuryDay";
import { HeartPace } from "./HeartPace";
import { StretchLink } from "./StretchLink";
import { Footer } from "./Footer";
import { Nav } from "./Nav";
import { RequireUser } from "./RequireUser";
import { filledConfirmLine } from "@/lib/activity-source";
import { ApiError, api, isSignedOut, previewing } from "@/lib/api";
import { chunkIndexed } from "@/lib/chunks";
import { useActivitySource } from "@/lib/use-activity-source";
import { createSaveQueue } from "@/lib/save-queue";
import { useAuth } from "@/lib/auth";
import { markOnResult } from "@/lib/motion";
import { formatDate, weekdayName } from "@/lib/plan";
import { numericInputMode } from "@/lib/numeric-input";
import { formatInputValue } from "@/lib/formatted-input";
import { postelOutbound } from "@/lib/postel-time";
import {
  PASTE_CHIPS_LABEL,
  PASTE_CLEAR,
  PASTE_CONFIRM,
  PASTE_HINT,
  PASTE_LABEL,
  confirmedPasteValues,
  pasteStatusNote,
  placePaste,
  readPastedSplits,
} from "@/lib/paste-splits";
import {
  acceptTimeKey,
  confirmCopy,
  filledTimes,
  prepFor,
  sessionDateHeading,
  sessionKind,
  tomorrowLabel,
  slotsFrom,
  timeFormatLine,
  watchlessSummary,
  type PrepBlock,
} from "@/lib/session";
import type { BikeOffer, CurrentSeason, LoggedActivity, SessionResponse } from "@/lib/types";
import { PurposeTag } from "./PurposeTag";
import { WhyLines } from "./WhyLines";
import {
  AthleteCoachProvider,
  CoachDayLabels,
  CoachFrom,
  CoachNotice,
  ShareFooter,
  coachValue,
  useAthleteTeam,
} from "./AthleteCoach";
import { ErrorText, LoadError } from "./ErrorText";
import { ClassificationRead } from "./ClassificationRead";
import { LogRun } from "./LogRun";
import { RaceCard } from "./RaceCard";
import { SessionAdjust } from "./MissedSessionCard";
import { QuickCheck, paceAfterCheck } from "./QuickCheck";
import { ChunkList } from "./present/ChunkList";
import { SaveFlash } from "./present/SaveLabel";
import { ResultNumber } from "./ResultNumber";
import "./vis-12.css";
import "./ux-02d.css";
import "./ux-02a.css";

type Mode = "loading" | "missing" | "nodate" | "bad" | "ready" | "rest" | "activity" | "error";
type SessionTab = "workout" | "details" | "log";

const SESSION_TABS: { id: SessionTab; label: string }[] = [
  { id: "workout", label: "Workout" },
  { id: "details", label: "Warm-up & details" },
  { id: "log", label: "Log a run" },
];

function SessionPageLink({ href, pageName }: { href: string; pageName: string }) {
  return (
    <Link className="rio-session-page-link" href={href} aria-label={`Open ${pageName} page`}>
      <span className="rio-session-page-link-label">Open page</span>
      <span aria-hidden="true">→</span>
    </Link>
  );
}

function SessionRowActions({
  href,
  pageName,
  date,
  checkId,
}: {
  href: string;
  pageName: string;
  date: string;
  checkId: string;
}) {
  return (
    <span className="rio-session-row-actions">
      <SessionPageLink href={href} pageName={pageName} />
      <VisualCheck kind="session" date={date} id={checkId} label={`Check ${checkId}`} />
    </span>
  );
}

export function SessionView({ initialDate = "" }: { initialDate?: string }) {
  const heading = sessionDateHeading(initialDate);
  return (
    <RequireUser title={heading.title} range={heading.range} pageClass="page-session">
      <SessionBody initialDate={heading.range} />
    </RequireUser>
  );
}

function SessionBody({ initialDate }: { initialDate: string }) {
  const { athlete, status } = useAuth();
  const statusRef = useRef(status);
  useEffect(() => {
    statusRef.current = status;
  }, [status]);
  const params = useSearchParams();
  const date = params.get("date") || initialDate || "";
  const activity = params.get("activity") || "";
  const [mode, setMode] = useState<Mode>("loading");
  const [session, setSession] = useState<SessionResponse | null>(null);
  const [extra, setExtra] = useState<LoggedActivity | null>(null);
  const [problem, setProblem] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [rise, setRise] = useState(false);
  const [easeLine, setEaseLine] = useState<string | null>(null);
  const [season, setSeason] = useState<CurrentSeason | null>(null);
  const team = useAthleteTeam(mode === "ready" || mode === "rest");

  async function load() {
    if (activity) {
      try {
        const body = await api.activities();
        const row = (body.logged || []).find((item) => item.id === activity) || null;
        if (row && !row.matched) {
          setExtra(row);
          setMode("activity");
          return;
        }
      } catch (caught) {
        if (caught instanceof ApiError && caught.status === 404) {
          setMode("missing");
          return;
        }
        if (!date) {
          setProblem(caught instanceof ApiError ? caught.message : "That session could not be loaded.");
          setMode("error");
          return;
        }
      }
    }
    if (!date) {
      if (previewing()) {
        setMode("nodate");
        return;
      }
      try {
        const season = await api.currentSeason();
        setMode(season ? "nodate" : "missing");
      } catch (caught) {
        setProblem(caught instanceof ApiError ? caught.message : "That session could not be loaded.");
        setMode("error");
      }
      return;
    }
    try {
      const [body, seasonBody] = await Promise.all([
        api.session(date),
        previewing() ? Promise.resolve(null) : api.currentSeason().catch(() => null),
      ]);
      setSession(body);
      setSeason(seasonBody);
      const template = (body.session?.template_id || "").trim();
      setMode(body.rest === true || !template ? "rest" : "ready");
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 404) {
        const missing = /no current season/i.test(caught.message);
        setMode(missing ? "missing" : "bad");
        return;
      }
      if (isSignedOut(caught) && statusRef.current !== "in") return;
      setProblem(caught instanceof ApiError ? caught.message : "That session could not be loaded.");
      setMode("error");
    }
  }

  useEffect(() => {
    const key = "rio-motion-page";
    const previous = window.sessionStorage.getItem(key);
    if (previous !== "session") {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setRise(true);
    }
    window.sessionStorage.setItem(key, "session");
    setEaseLine(null);
    void load();
    // The date and the activity id are the page. attempt re-runs a failed load.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [date, activity, attempt]);

  const urlHeading = sessionDateHeading(date);
  const dateFormat = athlete?.prefs.date_format === "short" ? "short" : "iso";
  const requestedDay = urlHeading.range;
  const heading =
    requestedDay
      ? urlHeading.title
      : mode === "activity" && extra
        ? weekdayName(extra.date) || "Activity"
        : mode === "ready" && session
          ? session.session.day_of_week || urlHeading.title
          : mode === "rest" && session
            ? session.session.day_of_week || urlHeading.title
            : urlHeading.title;
  const range =
    requestedDay
      ? formatDate(requestedDay, dateFormat)
      : mode === "activity" && extra
        ? extra.date
        : mode === "ready" && session
          ? session.shown_date || session.date
          : mode === "rest" && session
            ? session.shown_date || session.date
            : urlHeading.range;

  const compact = athlete?.prefs.compact === true;
  const coach = coachValue(
    team.team,
    season?.plan?.races,
    athlete?.today || "",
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
    <div className={compact ? "page-session rio-v3 rio-vis12 is-compact" : "page-session rio-v3 rio-vis12"}>
      <Nav />
      <main className={rise ? "rio-stagger" : undefined}>
        <header className="rio-hero">
          <h1>{heading}</h1>
          {mode === "ready" && session ? <PurposeTag purpose={session.purpose} /> : null}
          {mode === "ready" && session ? (
            <WhyLines
              why={session.why_today}
              pace={paceAfterCheck(session.pace_why, easeLine)}
              codes={session.session.reason_codes}
            />
          ) : null}
          {range ? <p className="rio-range">{range}</p> : null}
          {tomorrowLabel(athlete?.today || "", session?.date || requestedDay) ? (
            <p className="rio-range">{tomorrowLabel(athlete?.today || "", session?.date || requestedDay)}</p>
          ) : null}
          {mode === "ready" && session ? (
            <>
              {session.label ? <h2 className="rio-range">{session.label}</h2> : null}
              <CoachDayLabels
                templateId={session.session.template_id}
                date={session.date}
                codes={session.session.reason_codes}
              />
              {session.prescription?.line ? <p className="rio-hero-chip">{session.prescription.line}</p> : null}
              {session.prescription?.tolerance ? (
                <p className="rio-range">Target range {session.prescription.tolerance}</p>
              ) : null}
            </>
          ) : null}
        </header>
        {mode === "loading" ? <p className="rio-wait">Loading</p> : null}
        {mode === "missing" ? (
          <>
            <p className="rio-empty">Generate a season on Start.</p>
            <p className="rio-season-prompt">
              <Link href="/start">Generate season plan</Link>
            </p>
          </>
        ) : null}
        {mode === "nodate" ? <p className="rio-empty">Open a workout from Home or Plan.</p> : null}
        {mode === "bad" ? <p className="rio-empty">That session is not in this plan.</p> : null}
        {mode === "rest" ? (
          <>
            <p className="rio-empty">Rest day</p>
            {session ? (
              <WhyLines why={session.why_today} pace={session.pace_why} codes={session.session.reason_codes} />
            ) : null}
            {session ? (
              <CoachDayLabels templateId={session.session.template_id} date={session.date} codes={session.session.reason_codes} />
            ) : null}
            {session ? <LogRun date={session.date} lockDate /> : null}
          </>
        ) : null}
        {mode === "error" ? <LoadError message={problem} onRetry={() => setAttempt((value) => value + 1)} /> : null}
        {mode === "activity" && extra ? <ActivityCard row={extra} /> : null}
        {mode === "ready" && session ? (
          <Workout
            key={`${session.date}:${session.digest}`}
            session={session}
            units={athlete?.prefs.units === "km" ? "km" : "miles"}
            today={athlete?.today || ""}
            onPace={setEaseLine}
            onSaved={() => void load()}
          />
        ) : null}
        <CoachNotice />
        {session && (mode === "ready" || mode === "rest") ? <CoachFrom dates={[session.date]} /> : null}
        <ShareFooter />
        <Footer page="session" />
      </main>
    </div>
    </AthleteCoachProvider>
  );
}

function ActivityCard({ row }: { row: LoggedActivity }) {
  return (
    <section className="rio-card">
      <p className="rio-mark-label">Activity</p>
      <p className="rio-name">{row.name || "Activity"}</p>
      {row.attribution ? <p className="rio-run-attribution">{row.attribution}</p> : null}
      {row.reps ? (
        <>
          <p className="rio-mark-label">Reps</p>
          <p>{row.reps}</p>
        </>
      ) : null}
      {row.volume ? (
        <>
          <p className="rio-mark-label">Volume</p>
          <p>{row.volume}</p>
        </>
      ) : null}
      {row.heart_rate ? (
        <>
          <p className="rio-mark-label">Avg HR</p>
          <p>{row.heart_rate}</p>
        </>
      ) : null}
    </section>
  );
}

function clock(seconds: number): string {
  const whole = Math.max(0, Math.round(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

function intervalTemplate(templateId: string | undefined): boolean {
  return /^(se|spd|an|rr|mv|ap)_/.test(templateId || "");
}

function ZoneTime({ zones }: { zones: SessionResponse["zones"] }) {
  if (!zones?.zones?.length) return null;
  return (
    <section className="rio-zone-breakdown" aria-label="Time in zone">
      <p className="rio-mark-label">Time in zone</p>
      <ul className="rio-zone-list">
        {zones.zones.map((row) => (
          <li key={row.zone}>
            <p className="rio-zone-name">
              Zone {row.zone} · {row.name}
            </p>
            <p className="rio-zone-bpm">{clock(row.seconds)}</p>
          </li>
        ))}
      </ul>
      {zones.warning ? <p className="rio-zone-warning">{zones.warning}</p> : null}
    </section>
  );
}

function HrHintLine({ copy }: { copy?: string | null }) {
  if (!copy) return null;
  return <p className="rio-hr-hint">{copy}</p>;
}

function Workout({
  session,
  units,
  today,
  onPace,
  onSaved,
}: {
  session: SessionResponse;
  units: string;
  today: string;
  onPace: (line: string | null) => void;
  onSaved: () => void;
}) {
  const [offer, setOffer] = useState<BikeOffer | null>(null);
  const params = useSearchParams();
  const [lapsUndone, setLapsUndone] = useState(session.auto_laps_undo === true);
  const [lapView, setLapView] = useState(session);
  const [fixingLaps, setFixingLaps] = useState(params.get("fix") === "laps");
  const [read, setRead] = useState(session.read_classification);
  const [tab, setTab] = useState<SessionTab>("workout");
  useEffect(() => {
    const media = window.matchMedia("(min-width: 960px)");
    const sync = () => {
      if (media.matches) setTab((current) => (current === "log" ? "workout" : current));
    };
    sync();
    media.addEventListener("change", sync);
    return () => media.removeEventListener("change", sync);
  }, []);
  const prescription = session.prescription;
  const note = session.note && session.viewed !== true ? session.note : null;
  const active = offer != null && (offer.offer || offer.swapped);
  const hideRun = offer?.swapped === true;
  const card = active && offer ? <BikeCard offer={offer} units={units} onOffer={setOffer} /> : null;
  const race = sessionKind(session.session) === "race";

  useEffect(() => {
    if (race) return;
    let live = true;
    api
      .bike(session.date)
      .then((body) => {
        if (live) setOffer(body);
      })
      .catch((caught: unknown) => {
        if (!live) return;
        if (caught instanceof ApiError) setOffer(null);
      });
    return () => {
      live = false;
    };
  }, [session.date, race]);

  const log =
    race || hideRun
      ? null
      : session.logging === "done"
        ? (
          <Watchless session={session} onSaved={onSaved} lapsUndone={lapsUndone} />
        )
        : session.boxes > 0
          ? (
            <ResultForm
              key={`${session.digest}:${session.summary}`}
              session={session}
              onSaved={onSaved}
              lapsUndone={lapsUndone}
            />
          )
          : null;
  const classifyRead = (
    <ClassificationRead
      classification={read}
      activityId={lapView.device_activity_id || session.device_activity_id || session.activity_id}
      date={session.date}
      onFixLaps={() => {
        setFixingLaps(true);
        setTab("workout");
        const node = document.getElementById("confirm-reps");
        if (node) node.scrollIntoView({ block: "start" });
      }}
      onConfirmed={(next) => setRead(next)}
    />
  );
  const deviceLaps = (
    <DeviceLaps
      key={(lapView.device_laps || []).map((lap) => lap.role || "work").join("-")}
      session={lapView}
      undone={lapsUndone}
      editing={fixingLaps}
      onUndo={(next) => {
        setLapsUndone(next.auto_laps_undo === true);
        setLapView({ ...session, ...next });
        if (next.read_classification) setRead(next.read_classification);
      }}
      onSaved={(next) => {
        setLapView({ ...session, ...next });
        if (next.read_classification) setRead(next.read_classification);
        setFixingLaps(false);
      }}
    />
  );
  const adjust = hideRun ? null : (
    <SessionAdjust
      date={session.date}
      templateId={session.session.template_id}
      quality={session.quality}
      actual={session.actual}
      reasonCodes={session.session.reason_codes}
      undo={session.undo}
      onSaved={onSaved}
    />
  );

  const blocks = prepFor(session.session);
  if (race) {
    // The 800 time form lives on the Plan page. This page does not add a second one.
    return (
      <RaceSession
        session={session}
        blocks={blocks}
        today={today}
        adjust={adjust}
        onPace={onPace}
        onSaved={onSaved}
      />
    );
  }
  const before = blocks.filter((block) => block.title !== "Cool-down" && block.title !== "Core");
  const cooldown = blocks.find((block) => block.title === "Cool-down");
  const corePrep = blocks.find((block) => block.title === "Core");

  return (
    <div className="rio-session-stack">
      <StretchLink today={session.date} />
      <div className="rio-segments rio-session-sections" role="tablist" aria-label="Session section">
        {SESSION_TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            id={`rio-session-tab-${item.id}`}
            aria-selected={tab === item.id}
            aria-controls={`rio-session-panel-${item.id}`}
            className={tab === item.id ? "is-selected" : undefined}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>
      <div className="rio-session-layout" data-tab={tab}>
        <div
          className="rio-session-panel rio-session-panel-workout"
          id="rio-session-panel-workout"
          role="tabpanel"
          aria-labelledby="rio-session-tab-workout"
        >
          <section className="rio-session-group" aria-label="Workout">
            <p className="rio-eyebrow">Workout</p>
            <section className="rio-card rio-session-box">
              <QuickCheck
                date={session.date}
                today={today}
                quality={session.quality}
                templateId={session.session.template_id}
                reasonCodes={session.session.reason_codes}
                race={session.race != null || session.race_today != null}
                stored={session.quick_check}
                onPace={onPace}
                onReload={onSaved}
              />
              <p className="rio-mark-label">Workout</p>
              {session.show_id && session.session.template_id ? (
                <p className="rio-template-id">{session.session.template_id}</p>
              ) : null}
              {session.match && !hideRun ? (
                <div className="rio-supplied">
                  <p className="rio-mark-label">Logged run</p>
                  {session.match.reps ? <Field label="Reps" value={session.match.reps} /> : null}
                  {session.match.work ? <Field label="Work" value={session.match.work} /> : null}
                  {session.match.heart_rate ? <Field label="Avg HR" value={session.match.heart_rate} /> : null}
                </div>
              ) : null}
              {!hideRun && (prescription?.block || prescription?.heart) ? (
                <div className="rio-pace">
                  {prescription?.block ? <p className="rio-pace-block">Block {prescription.block}</p> : null}
                  <HeartPace heart={prescription.heart} />
                </div>
              ) : null}
              {classifyRead}
              {deviceLaps}
              {log}
              {adjust}
              {session.heart_rate ? <Field label="Avg HR" value={session.heart_rate} /> : null}
              {intervalTemplate(session.session?.template_id) ? null : <HrHintLine copy={session.hr_hint?.copy} />}
              <ZoneTime
                zones={
                  intervalTemplate(session.session?.template_id) && session.zones
                    ? { ...session.zones, warning: "" }
                    : session.zones
                }
              />
              {session.hr_fallback ? (
                <p className="rio-hr-fallback">{session.hr_fallback}</p>
              ) : null}
              <section className="rio-session-section">
                <p className="rio-mark-label">Reasons</p>
                {session.reasons.length ? (
                  session.reasons.map((line) => (
                    <p className="rio-reason" key={line}>
                      {line}
                    </p>
                  ))
                ) : (
                  <p className="rio-empty">—</p>
                )}
              </section>
            </section>
            {active && offer ? <div className="rio-card rio-session-box">{card}</div> : null}
          </section>
        </div>
        <div
          className="rio-session-panel rio-session-panel-details"
          id="rio-session-panel-details"
          role="tabpanel"
          aria-labelledby="rio-session-tab-details"
        >
          {!hideRun && before.length ? (
            <section className="rio-session-group" aria-label="Before workout">
              <p className="rio-eyebrow">Before workout</p>
              {before.map((block) => (
                <Disclosure
                  className="rio-session-box"
                  title={block.title}
                  key={block.title}
                  action={
                    <SessionRowActions href="/stretch" pageName="Stretching" date={session.date} checkId={block.title} />
                  }
                >
                  <PrepBody block={block} />
                </Disclosure>
              ))}
            </section>
          ) : null}
          {!hideRun ? (
            <section className="rio-session-group" aria-label="Details">
              <p className="rio-eyebrow">Details</p>
              <Disclosure
                className="rio-session-box"
                title="Details"
                action={<VisualCheck kind="session" date={session.date} id="Details" label="Check Details" />}
              >
                <Field label="Structure" value={session.structure || "—"} />
                <Field label="Target outcome" value={session.target || "—"} />
              </Disclosure>
            </section>
          ) : null}
          <section className="rio-session-group" aria-label="After workout">
            <p className="rio-eyebrow">After workout</p>
            {!hideRun && cooldown ? (
              <Disclosure
                className="rio-session-box"
                title={cooldown.title}
                action={
                  <SessionRowActions href="/stretch" pageName="Stretching" date={session.date} checkId={cooldown.title} />
                }
              >
                <PrepBody block={cooldown} />
              </Disclosure>
            ) : null}
            <Disclosure
              className="rio-session-box"
              title="Core"
              action={<SessionRowActions href="/core" pageName="Core" date={session.date} checkId="Core" />}
            >
              {corePrep ? <PrepBody block={corePrep} /> : null}
              <CoreDay key={`${session.date}-core`} date={session.date} session={session.session} bare hideDisclaimer />
            </Disclosure>
            <FoamDay
              key={`${session.date}-foam`}
              date={session.date}
              session={session.session}
              hideDisclaimer
              action={<SessionRowActions href="/foam" pageName="Foam rolling" date={session.date} checkId="Foam rolling" />}
            />
            <Disclosure
              className="rio-session-box"
              title="Stretching"
              action={<SessionRowActions href="/stretch" pageName="Stretching" date={session.date} checkId="Stretching" />}
            >
              <StretchLink today={session.date} pageLinks />
            </Disclosure>
            <Disclosure
              className="rio-session-box"
              title="Injury prevention"
              action={
                <SessionRowActions href="/recovery" pageName="Recovery" date={session.date} checkId="Injury prevention" />
              }
            >
              <InjuryDay key={session.date} date={session.date} bare />
            </Disclosure>
          </section>
        </div>
        <div
          className="rio-session-panel rio-session-panel-log"
          id="rio-session-panel-log"
          role="tabpanel"
          aria-labelledby="rio-session-tab-log"
        >
          {hideRun ? null : <LogRun date={session.date} lockDate showReps={session.quality} />}
        </div>
      </div>
      {note?.headline && note.body ? <Insight session={session} note={note} onSaved={onSaved} /> : null}
    </div>
  );
}

function RaceSession({
  session,
  blocks,
  today,
  adjust,
  onPace,
  onSaved,
}: {
  session: SessionResponse;
  blocks: PrepBlock[];
  today: string;
  adjust: ReactNode;
  onPace: (line: string | null) => void;
  onSaved: () => void;
}) {
  const before = blocks.filter((block) => block.title !== "Cool-down");
  const cooldown = blocks.find((block) => block.title === "Cool-down");
  const note = session.note && session.viewed !== true ? session.note : null;
  return (
    <div className="rio-session-stack rio-race-day">
      <StretchLink today={session.date} />
      <section className="rio-session-group" aria-label="Before the race">
        <p className="rio-eyebrow">Before the race</p>
        {before.map((block) => (
          <Disclosure className="rio-session-box" title={block.title} key={block.title}>
            <PrepBody block={block} />
          </Disclosure>
        ))}
      </section>
      <section className="rio-session-group" aria-label="Race splits and cues">
        <p className="rio-eyebrow">Race splits and cues</p>
        <section className="rio-card rio-session-box rio-race-card" aria-label="Race card">
          <QuickCheck
            date={session.date}
            today={today}
            quality={session.quality}
            templateId={session.session.template_id}
            reasonCodes={session.session.reason_codes}
            race={session.race != null || session.race_today != null}
            stored={session.quick_check}
            onPace={onPace}
            onReload={onSaved}
          />
          <RaceCard goal={session.race} today={session.race_today} />
          <Disclosure title="Details">
            <Field label="Structure" value={session.structure || "—"} />
            <Field label="Target outcome" value={session.target || "—"} />
          </Disclosure>
          {adjust}
          <section className="rio-session-section">
            <p className="rio-mark-label">Reasons</p>
            {session.reasons.length ? (
              session.reasons.map((line) => (
                <p className="rio-reason" key={line}>
                  {line}
                </p>
              ))
            ) : (
              <p className="rio-empty">—</p>
            )}
          </section>
        </section>
      </section>
      <section className="rio-session-group" aria-label="Notes">
        <p className="rio-eyebrow">Notes</p>
        {note?.headline && note.body ? (
          <Insight session={session} note={note} onSaved={onSaved} />
        ) : (
          <section className="rio-card rio-session-box">
            <p className="rio-note">—</p>
          </section>
        )}
      </section>
      <section className="rio-session-group" aria-label="After the race">
        <p className="rio-eyebrow">After the race</p>
        {cooldown ? (
          <Disclosure className="rio-session-box" title={cooldown.title}>
            <PrepBody block={cooldown} />
          </Disclosure>
        ) : null}
        <LogRun date={session.date} lockDate />
      </section>
    </div>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <section className="rio-session-section">
      <p className="rio-mark-label">{label}</p>
      <p className="rio-note">{value}</p>
    </section>
  );
}

function PrepBody({ block }: { block: PrepBlock }) {
  return (
    <>
      {(block.lines || []).map((line) => (
        <p className="rio-prep-line" key={line}>
          {line}
        </p>
      ))}
      {(block.lead || []).map((lead, index) => (
        <div key={lead}>
          <p className="rio-prep-lead">{lead}</p>
          {(block.groups?.[index] || []).length ? (
            <ChunkList items={block.groups?.[index] || []} itemKey={(item) => item}>
              {(item) => item}
            </ChunkList>
          ) : null}
        </div>
      ))}
    </>
  );
}

const LAP_ROLE_LABEL: Record<string, string> = {
  work: "work",
  rest: "rest",
  warmup: "warm-up",
  cooldown: "cool-down",
};

function DeviceLaps({
  session,
  undone,
  editing,
  onUndo,
  onSaved,
}: {
  session: SessionResponse;
  undone: boolean;
  editing: boolean;
  onUndo: (next: {
    device_laps?: SessionResponse["device_laps"];
    auto_laps_merged?: boolean;
    auto_laps_undo?: boolean;
    classification?: SessionResponse["classification"];
    read_classification?: SessionResponse["read_classification"];
    original_laps?: SessionResponse["original_laps"];
  }) => void;
  onSaved: (next: {
    device_laps?: SessionResponse["device_laps"];
    auto_laps_merged?: boolean;
    auto_laps_undo?: boolean;
    classification?: SessionResponse["classification"];
    read_classification?: SessionResponse["read_classification"];
    original_laps?: SessionResponse["original_laps"];
  }) => void;
}) {
  const laps = session.device_laps || [];
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [roles, setRoles] = useState(laps.map((lap) => lap.role || "work"));
  if (!laps.length) return null;
  const merged = session.auto_laps_merged === true && !undone;
  return (
    <div className="rio-confirm" id="confirm-reps">
      <p className="rio-mark-label">Confirm reps</p>
      {editing ? (
        <ul className="rio-device-laps" aria-label="Lap roles">
          {laps.map((lap, index) => (
            <li key={`${lap.role || "work"}-${index}`}>
              <label>
                Lap {index + 1}
                <select
                  aria-label={`Lap ${index + 1} role`}
                  value={roles[index] || "work"}
                  onChange={(event) => {
                    const next = roles.slice();
                    next[index] = event.target.value;
                    setRoles(next);
                  }}
                >
                  <option value="warmup">warm-up</option>
                  <option value="work">work</option>
                  <option value="rest">rest</option>
                  <option value="cooldown">cool-down</option>
                </select>
              </label>
            </li>
          ))}
        </ul>
      ) : (
        <ul className="rio-device-laps" aria-label="Lap roles">
          {laps.map((lap, index) => (
            <li key={`${lap.role || "work"}-${index}`}>
              Lap {index + 1} · {LAP_ROLE_LABEL[lap.role || "work"] || "work"}
            </li>
          ))}
        </ul>
      )}
      {editing ? (
        <button
          type="button"
          className="rio-secondary"
          disabled={busy || previewing()}
          onClick={() => {
            if (previewing()) return;
            setBusy(true);
            setError("");
            const splits = laps.map((lap, index) => ({ ...lap, role: roles[index] || lap.role || "work" }));
            void api
              .saveLaps(session.date, splits)
              .then((body) => onSaved(body))
              .catch((caught: unknown) => {
                setError(caught instanceof ApiError ? caught.message : "Those laps could not be saved.");
              })
              .finally(() => setBusy(false));
          }}
        >
          Save laps
        </button>
      ) : null}
      {merged ? (
        <>
          <p className="rio-settings-note">Auto-laps combined into one run</p>
          <button
            type="button"
            className="rio-secondary"
            disabled={busy || previewing()}
            onClick={() => {
              if (previewing()) return;
              setBusy(true);
              setError("");
              void api
                .autoLaps(session.date, true)
                .then((body) => onUndo(body))
                .catch((caught: unknown) => {
                  setError(caught instanceof ApiError ? caught.message : "Those laps could not be restored.");
                })
                .finally(() => setBusy(false));
            }}
          >
            Undo
          </button>
        </>
      ) : null}
      {error ? <ErrorText>{error}</ErrorText> : null}
    </div>
  );
}

function ResultForm({
  session,
  onSaved,
  lapsUndone,
}: {
  session: SessionResponse;
  onSaved: () => void;
  lapsUndone: boolean;
}) {
  const count = session.boxes;
  const seeded = (session.seed || []).map((slot) => (slot == null ? "" : String(slot)));
  while (seeded.length < count) seeded.push("");
  const [values, setValues] = useState(seeded.slice(0, count));
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState<{ text: string; slots: (number | null)[] } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [acknowledged, setAcknowledged] = useState(false);
  const [ring, setRing] = useState(false);
  const [stravaOk, setStravaOk] = useState(false);
  const { showIntervals } = useActivitySource();
  const fromStrava = session.seed_from_strava === true && !session.summary;
  const handled = useRef(filledTimes(seeded.slice(0, count)));
  const timer = useRef<number | null>(null);
  const digestRef = useRef(session.digest);
  const queue = useRef(createSaveQueue<{ text: string; slots: (number | null)[] }>());

  function schedule(nextValues: string[]) {
    if (timer.current) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => {
      const text = filledTimes(nextValues);
      if (fromStrava && !stravaOk && text === filledTimes(seeded.slice(0, count))) return;
      if (text === handled.current) return;
      handled.current = text;
      if (!text) {
        setPending(null);
        setAcknowledged(false);
        return;
      }
      const slots = slotsFrom(nextValues);
      if (session.confirm_adapt) {
        setPending({ text, slots });
        return;
      }
      requestSave(text, slots, "queue");
    }, 350);
  }

  function takePaste(text: string) {
    if (timer.current) window.clearTimeout(timer.current);
    setDraft(text);
    setPending(null);
  }

  function confirmPaste() {
    const reading = readPastedSplits(draft);
    if (!reading.ok) return;
    const placed = confirmedPasteValues(true, reading.splits, count);
    if (!placed.ok || previewing()) return;
    if (timer.current) window.clearTimeout(timer.current);
    setValues(placed.values);
    setDraft("");
    setPending(null);
    const text = filledTimes(placed.values);
    const slots = slotsFrom(placed.values);
    handled.current = text;
    if (!text) return;
    requestSave(text, slots, "once");
  }

  function requestSave(text: string, slots: (number | null)[], mode: "once" | "queue") {
    if (previewing()) return;
    const flight = queue.current.push({ text, slots }, mode, async (next) => {
      setError("");
      try {
        const saved = await api.postResult(
          { date: session.date, text: next.text, slots: next.slots, auto_laps_undo: lapsUndone },
          digestRef.current,
        );
        if (saved.digest) digestRef.current = saved.digest;
        setPending(null);
        setAcknowledged(Boolean(next.text));
        if (next.text) {
          setRing(false);
          window.requestAnimationFrame(() => setRing(true));
        } else {
          setRing(false);
        }
        onSaved();
        if (saved.insight?.status === "pending") {
          window.setTimeout(onSaved, 700);
          window.setTimeout(onSaved, 1600);
        }
      } catch (caught) {
        setError(caught instanceof ApiError ? caught.message : "That result could not be saved.");
      }
    });
    if (!flight) return;
    setBusy(true);
    void flight.then(() => setBusy(false));
  }

  const reading = draft.trim() ? readPastedSplits(draft) : null;
  const placed = reading && reading.ok ? placePaste(reading.splits, count) : null;
  const pasteNote = pasteStatusNote(reading, placed);

  return (
    <section className="rio-result">
      <p className="rio-settings-note">Times save as you type.</p>
      {fromStrava && !stravaOk ? (
        <div className="rio-confirm">
          <p className="rio-settings-note">{filledConfirmLine(showIntervals)}</p>
          <button
            type="button"
            className="rio-primary"
            disabled={busy || !filledTimes(values)}
            onClick={() => {
              setStravaOk(true);
              const text = filledTimes(values);
              const slots = slotsFrom(values);
              if (!text) return;
              if (session.confirm_adapt) {
                setPending({ text, slots });
                return;
              }
              requestSave(text, slots, "once");
            }}
          >
            Confirm reps
          </button>
        </div>
      ) : null}
      <p className="rio-mark-label">Result</p>
      {count > 1 ? <p className="rio-rep-note">Enter the time for each rep.</p> : null}
      <p className="rio-settings-note">{timeFormatLine(session.targets)}</p>
      <label className="rio-paste" htmlFor={`paste-splits-${session.date}`}>
        {PASTE_LABEL}
        <textarea
          id={`paste-splits-${session.date}`}
          rows={3}
          value={draft}
          aria-describedby={`paste-splits-hint-${session.date}`}
          onChange={(event) => takePaste(event.target.value)}
        />
      </label>
      <p className="rio-settings-note" id={`paste-splits-hint-${session.date}`}>
        {PASTE_HINT}
      </p>
      {reading && reading.ok && reading.splits.length ? (
        <ul className="rio-split-chips" aria-label={PASTE_CHIPS_LABEL}>
          {reading.splits.map((split, index) => (
            <li className="rio-split-chip" key={`${split.text}-${index}`}>
              {split.text}
              {split.text.includes(":") ? <span className="rio-split-seconds"> {split.seconds} s</span> : null}
            </li>
          ))}
        </ul>
      ) : null}
      {pasteNote ? <p className="rio-settings-note">{pasteNote}</p> : null}
      {draft.trim() ? (
        <div className="rio-paste-actions">
          <button type="button" className="rio-primary" disabled={busy || !placed?.ok} onClick={confirmPaste}>
            {PASTE_CONFIRM}
          </button>
          <button type="button" className="rio-secondary" onClick={() => setDraft("")}>
            {PASTE_CLEAR}
          </button>
        </div>
      ) : null}
      <div className="rio-rep-groups">
        {chunkIndexed(values).map((group) => {
          const first = group[0].index + 1;
          return (
            <div className={count === 1 ? "rio-rep-group is-single" : "rio-rep-group"} key={first}>
              {group.map(({ item: value, index }) => (
                <label key={index} className={ring && value.trim() ? "is-rep-saved" : undefined}>
                  {count > 1 ? `Rep ${index + 1}` : "Time"}
                  <input
                    inputMode="decimal"
                    aria-label={count > 1 ? `Rep ${index + 1}` : "Time"}
                    placeholder={session.targets?.[index] || undefined}
                    value={value}
                    onPaste={(event) => {
                      const text = event.clipboardData.getData("text");
                      if (!text.trim()) return;
                      event.preventDefault();
                      takePaste(text);
                    }}
                    onChange={(event) => {
                      const cleaned = formatInputValue(event.target.value, "repClock");
                      const next = acceptTimeKey(value, cleaned);
                      const nextValues = values.map((item, itemIndex) => (itemIndex === index ? next : item));
                      setValues(nextValues);
                      schedule(nextValues);
                    }}
                  />
                </label>
              ))}
            </div>
          );
        })}
      </div>
      {session.summary ? (
        <p className="rio-week-meta">
          <ResultNumber
            text={session.summary}
            mark={markOnResult(session.summary)}
            onceId={`${session.date}:${session.summary}`}
          />
        </p>
      ) : null}
      {pending ? (
        <div className="rio-confirm">
          <p className="rio-week-meta">{confirmCopy("result")}</p>
          <button
            type="button"
            className="rio-primary"
            disabled={busy}
            aria-busy={busy}
            onClick={() => requestSave(pending.text, pending.slots, "once")}
          >
            Confirm
          </button>
          <button type="button" className="rio-secondary" onClick={() => setPending(null)}>
            Cancel
          </button>
        </div>
      ) : null}
      {error ? <ErrorText>{error}</ErrorText> : null}
      <SaveFlash busy={busy} error={error} show={acknowledged && filledTimes(values) !== ""} />
    </section>
  );
}

function Watchless({
  session,
  onSaved,
  lapsUndone,
}: {
  session: SessionResponse;
  onSaved: () => void;
  lapsUndone: boolean;
}) {
  const saved = session.actual;
  const same = saved && saved.template_id === session.session.template_id ? saved : null;
  const [time, setTime] = useState("");
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [busy, setBusy] = useState(false);
  const queue = useRef(createSaveQueue<boolean>());
  if (same?.completed) {
    const text = watchlessSummary(same);
    return (
      <p className="rio-week-meta">
        <ResultNumber text={text} mark={same.mark} onceId={`${session.date}:${text}`} />
      </p>
    );
  }

  function send(missed: boolean) {
    if (previewing()) return;
    const flight = queue.current.push(missed, "once", async (flag) => {
      setError("");
      try {
        const spoken = postelOutbound(time);
        await api.watchless({
          date: session.date,
          outcome: "",
          time: spoken === null ? time : spoken,
          missed: flag,
          auto_laps_undo: lapsUndone,
        });
        setPending(false);
        onSaved();
      } catch (caught) {
        setError(caught instanceof ApiError ? caught.message : "That workout could not be saved.");
      }
    });
    if (!flight) return;
    setBusy(true);
    void flight.then(() => setBusy(false));
  }

  function done() {
    if (session.quality && session.confirm_adapt && time.trim()) {
      setPending(true);
      setError("");
      return;
    }
    void send(false);
  }

  return (
    <section className="rio-watchless">
      {same?.missed ? <p className="rio-settings-note">Saved as couldn&apos;t finish. Finished after all? Tap Done.</p> : null}
      {session.quality ? (
        <p className="rio-settings-note">A clock time is graded by the rules. Done with no time does not set a mark.</p>
      ) : null}
      {open ? (
        <>
          <label htmlFor={`done-time-${session.date}`}>Time</label>
          <input
            id={`done-time-${session.date}`}
            placeholder="1:12.4"
            inputMode={numericInputMode("clock")}
            value={time}
            onChange={(event) => setTime(formatInputValue(event.target.value, "repClock"))}
          />
          <p className="rio-settings-note">Optional. One clock time, like 1:12.4. Leave it blank to finish without one.</p>
        </>
      ) : null}
      <div className="rio-done-row">
        <button type="button" className="rio-primary" onClick={done} disabled={busy} aria-busy={busy}>
          Done
        </button>
        <button type="button" className="rio-secondary" onClick={() => send(true)} disabled={busy} aria-busy={busy}>
          Couldn&apos;t finish
        </button>
        <button type="button" className="rio-text-link" onClick={() => setOpen((value) => !value)}>
          Add a time
        </button>
      </div>
      {pending ? (
        <div className="rio-confirm">
          <p className="rio-week-meta">{confirmCopy("workout")}</p>
          <button type="button" className="rio-primary" onClick={() => send(false)} disabled={busy} aria-busy={busy}>
            Confirm
          </button>
          <button type="button" className="rio-secondary" onClick={() => setPending(false)}>
            Cancel
          </button>
        </div>
      ) : null}
      {error ? <ErrorText>{error}</ErrorText> : null}
    </section>
  );
}

function Insight({
  session,
  note,
  onSaved,
}: {
  session: SessionResponse;
  note: { headline?: string; body?: string; carry_forward?: string };
  onSaved: () => void;
}) {
  const [error, setError] = useState("");
  return (
    <section className="rio-insight">
      <p className="rio-insight-headline">{note.headline}</p>
      <p>{note.body}</p>
      {note.carry_forward ? (
        <Expander title="Carry forward">
          <p>{note.carry_forward}</p>
        </Expander>
      ) : null}
      <button
        type="button"
        className="rio-secondary"
        onClick={() => {
          void api
            .viewNote(session.date, note)
            .then(onSaved)
            .catch((caught) => setError(caught instanceof ApiError ? caught.message : "That note could not be saved."));
        }}
      >
        Got it
      </button>
      {error ? <ErrorText>{error}</ErrorText> : null}
    </section>
  );
}
