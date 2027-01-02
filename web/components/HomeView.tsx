"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Expander } from "./Expander";
import { HeartPace } from "./HeartPace";
import { Footer, PhotoCredit } from "./Footer";
import { shareHero } from "./present/motion";
import { Nav } from "./Nav";
import { PreviewBanner } from "./PreviewBanner";
import { SkeletonBlocks } from "./PageSkeleton";
import { RequireUser } from "./RequireUser";
import { ReviewPrompt } from "./ReviewPrompt";
import { StretchLink } from "./StretchLink";
import { TrackArt } from "./TrackArt";
import { ResultNumber } from "./ResultNumber";
import { ApiError, api, isSignedOut, peekHome, previewing, stopPreview, termsRequired } from "@/lib/api";
import { createSaveQueue } from "@/lib/save-queue";
import { useAuth } from "@/lib/auth";
import { takeIntroMark } from "@/lib/enter";
import { HR_PROMPT_KEY, heartPromptOpen, heartRateSatisfied, subscribeHeartRate } from "@/lib/landing";
import { pageShouldRise } from "@/lib/motion";
import { sourceSentence } from "@/lib/activity-source";
import { linkError, phaseLine } from "@/lib/plan";
import { useActivitySource } from "@/lib/use-activity-source";
import { homeGreeting, homePlanTitle } from "@/lib/home-name";
import { isPromptSource, type PromptSource } from "@/lib/review-prompt";
import { useReviewsEnabled } from "@/lib/reviews-flag";
import { postelOutbound } from "@/lib/postel-time";
import { numericInputMode } from "@/lib/numeric-input";
import { formatInputValue } from "@/lib/formatted-input";
import { AUTH_HARD_TIMEOUT_MS, AUTH_WAKE_HINT_MS, AUTH_WAKE_PAGE, useLoadDeadline, useSlowFlag } from "@/lib/skeleton";
import type { HomeResponse, WorkoutCard } from "@/lib/types";
import { ErrorText } from "./ErrorText";
import { PurposeTag } from "./PurposeTag";
import { WhyLines } from "./WhyLines";
import { IntervalsHomeCard } from "./IntervalsHomeCard";
import { RaceCard } from "./RaceCard";
import { RaceWeekCard } from "./RaceWeekCard";
import { SessionAdjust } from "./MissedSessionCard";
import { raceDayButton } from "@/lib/race-day";
import { controlClass, dayRoleSentences, homeAction, phaseSentence, phaseStat, workoutCardLine } from "@/lib/vis-11";
import "./vis-11.css";

const MARKS: Record<string, string> = {
  on_track: "On track",
  not_hitting: "Not hitting",
  smashing: "Smashing",
};

function phaseText(phase: string | undefined): string {
  return phaseLine(phase || "") || "—";
}

function markText(mark: { week?: number; mark?: string } | null | undefined): string {
  if (!mark || typeof mark.week !== "number" || !mark.mark || !(mark.mark in MARKS)) {
    return "No timed run yet";
  }
  return `Week ${mark.week} · ${MARKS[mark.mark]}`;
}

function headline(days: number | null | undefined, goal: string): ReactNode {
  if (typeof days === "number") {
    const unit = days === 1 ? "day" : "days";
    return (
      <>
        <span className="rio-display-num">
          <Countdown days={days} />
        </span>
        <span className="rio-display-rest">
          {" "}
          {unit} to your {goal || "goal"} 800{"\u00A0"}m
        </span>
      </>
    );
  }
  return "—";
}

function HomeCredit() {
  return (
    <PhotoCredit onPhoto href="https://www.pexels.com/photo/birds-eye-view-of-athletics-stadium-18588227/">
      Photo by Gaby Lopez on Pexels
    </PhotoCredit>
  );
}

function Countdown({ days }: { days: number }) {
  return <span className="rio-result-num">{String(days)}</span>;
}

function edgeClass(text: string): string {
  const value = text.toLowerCase();
  if (/\blong\b/.test(value)) return "is-long";
  if (/\beasy\b/.test(value)) return "is-easy";
  if (/\bspeed\b/.test(value) || /×/.test(text)) return "is-speed";
  return "";
}

function WorkoutFacts({ card, title, showId }: { card: WorkoutCard; title: string; showId: boolean }) {
  const facts = card.facts;
  const prescription = card.prescription;
  const templateId = (card.template_id || "").trim();
  const work = card.template_id ? card.label || "—" : "Rest day";
  const line = workoutCardLine(card.day_of_week, work);
  return (
    <div className="rio-track-facts">
      <div className="rio-track-fact">
        <p className="rio-mark-label">{title}</p>
        <p className="rio-track-day">
          {card.day_of_week || "—"}
          <span className="rio-track-sub">{card.shown_date || card.date || ""}</span>
        </p>
        {line ? <p className="rio-card-line">{line}</p> : null}
        <PurposeTag purpose={card.purpose} />
      </div>
      <WhyLines why={card.why_today} pace={card.pace_why} />
      <Fact label="Distance" value={facts?.distance || "—"} />
      <Fact label="Pace" value={facts?.pace || "—"} />
      <Fact label="Rest" value={facts?.rest || "—"} />
      <Fact label="Reps" value={facts?.reps || "—"} />
      {showId && templateId ? <div className="rio-template-id rio-track-id">{templateId}</div> : null}
      {prescription?.line ? <p className="rio-pace-line">{prescription.line}</p> : null}
      {prescription?.tolerance ? <p className="rio-pace-range">Target range {prescription.tolerance}</p> : null}
      {prescription?.block ? <p className="rio-pace-block">Block {prescription.block}</p> : null}
      <HeartPace heart={prescription?.heart} />
    </div>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="rio-track-fact">
      <p className="rio-mark-label">{label}</p>
      <p className="rio-track-fact-value">{value}</p>
    </div>
  );
}

export function HomeView({ reviewsOn = true }: { reviewsOn?: boolean }) {
  return (
    <RequireUser variant="home">
      <HomeBody reviewsOn={reviewsOn} />
    </RequireUser>
  );
}

function HomeBody({ reviewsOn }: { reviewsOn: boolean }) {
  const router = useRouter();
  const { status } = useAuth();
  const layoutReviews = useReviewsEnabled();
  const showReviews = reviewsOn && layoutReviews;
  const statusRef = useRef(status);
  useEffect(() => {
    statusRef.current = status;
  }, [status]);
  const [home, setHome] = useState<HomeResponse | null>(() => peekHome());
  const [fresh, setFresh] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [linkProblem, setLinkProblem] = useState("");
  const [rise, setRise] = useState(false);
  const [readOnly, setReadOnly] = useState(false);
  const [prompt, setPrompt] = useState<"pending" | "open" | "closed">("pending");
  const [reviewPrompt, setReviewPrompt] = useState<"pending" | "closed" | PromptSource>(
    showReviews ? "pending" : "closed",
  );
  const source = useActivitySource();
  const waiting = !linkProblem && !home;
  const expire = useCallback(() => {
    setError("Home could not be loaded.");
  }, []);
  const waking = useSlowFlag(waiting, AUTH_WAKE_HINT_MS);
  useLoadDeadline(waiting, expire, AUTH_HARD_TIMEOUT_MS);

  useEffect(() => {
    let live = true;
    const apply = (open: boolean) => {
      if (live) setPrompt(open ? "open" : "closed");
    };
    const read = () => {
      const dismissed = window.sessionStorage.getItem(HR_PROMPT_KEY) === "1";
      if (dismissed || heartRateSatisfied()) {
        apply(false);
        return;
      }
      void api
        .heartRate()
        .then((profile) => {
          if (!live) return;
          const stillDismissed = window.sessionStorage.getItem(HR_PROMPT_KEY) === "1";
          apply(heartPromptOpen(profile, stillDismissed, heartRateSatisfied()));
        })
        .catch(() => apply(false));
    };
    read();
    const stop = subscribeHeartRate(() => {
      if (heartRateSatisfied()) apply(false);
    });
    window.addEventListener("focus", read);
    return () => {
      live = false;
      stop();
      window.removeEventListener("focus", read);
    };
  }, []);

  useEffect(() => {
    if (!showReviews) return;
    let live = true;
    void api
      .reviewPrompt(false)
      .then((body) => {
        if (!live) return;
        setReviewPrompt(body.ask && isPromptSource(body.source) ? body.source : "closed");
      })
      .catch(() => {
        if (live) setReviewPrompt("closed");
      });
    return () => {
      live = false;
    };
  }, [showReviews]);

  useEffect(() => {
    const key = "rio-motion-page";
    const previous = window.sessionStorage.getItem(key);
    if (pageShouldRise(previous, "home")) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setRise(true);
    }
    window.sessionStorage.setItem(key, "home");
  }, []);

  async function load(justGenerated = false) {
    const body = await api.home(justGenerated);
    setHome(body);
    if (takeIntroMark()) void api.patchSettings({ intro_seen: true }).catch(() => undefined);
  }

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("preview") === "test") window.sessionStorage.setItem("rio_test_preview", "1");
    const linked = linkError(params);
    if (linked) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setLinkProblem(linked);
      return;
    }
    setReadOnly(previewing());
    const generated = params.get("just_generated") === "true";
    const warm = peekHome(generated);
    if (warm) {
      setHome(warm);
    }
    void load(generated)
      .then(() => {
        setError("");
        setFresh(true);
      })
      .catch((caught) => {
        if (isSignedOut(caught) && statusRef.current !== "in") return;
        if (termsRequired(caught)) return;
        if (caught instanceof ApiError && caught.status === 403 && previewing()) {
          stopPreview();
          router.replace("/home");
          return;
        }
        setError(caught instanceof ApiError ? caught.message : "Home could not be loaded.");
      });
  }, [router, attempt]);

  const compact = home?.athlete.prefs.compact === true;
  const reviewOpen = showReviews && !error && reviewPrompt !== "closed" && reviewPrompt !== "pending";
  const action = homeAction({
    error: Boolean(error),
    review: reviewOpen,
    broken: Boolean(home?.broken),
    hasSeason: Boolean(home?.season),
    hasNext: Boolean(home?.season?.next),
    heartPrompt: prompt === "open",
  });
  const pageClass = compact ? "page-home rio-v3 rio-vis11 is-compact" : "page-home rio-v3 rio-vis11";
  return (
    <div className={pageClass}>
      <Nav />
      <main className={rise ? "rio-stagger" : undefined}>
        {readOnly || home?.preview?.active ? <PreviewBanner banner={home?.preview?.banner} /> : null}
        {linkProblem ? (
          <header className="rio-hero rio-home-hero">
            <h1>Home</h1>
            <ErrorText>{linkProblem}</ErrorText>
            <HomeCredit />
          </header>
        ) : null}
        {error && !fresh ? (
          <div className="rio-load-error">
            <ErrorText>{error}</ErrorText>
            <button type="button" className="rio-primary" onClick={() => setAttempt((value) => value + 1)}>
              Try again
            </button>
          </div>
        ) : null}
        {/* The heart-rate card is part of this first paint, so Home keeps its place. */}
        {!linkProblem && !error && !(home && prompt !== "pending" && reviewPrompt !== "pending") ? (
          <>
            {waking ? <p className="rio-wait">{AUTH_WAKE_PAGE}</p> : null}
            <SkeletonBlocks variant="home" />
          </>
        ) : null}
        {home && prompt !== "pending" && reviewPrompt !== "pending" && !linkProblem ? (
          <div className="rio-home-stack">
            {prompt === "open" ? (
              <div className="rio-hr-slot is-open">
                <HeartRatePrompt action={action} onDismiss={() => setPrompt("closed")} />
              </div>
            ) : null}
            {showReviews && reviewPrompt !== "closed" && !error ? (
              <ReviewPrompt source={reviewPrompt} standing={false} onOptOut={() => setReviewPrompt("closed")} />
            ) : null}
            <HomeMain
              home={home}
              readOnly={readOnly}
              showIntervals={source.showIntervals}
              action={action}
              reload={() => void load(false)}
            />
          </div>
        ) : null}
        <Footer page="home" />
      </main>
    </div>
  );
}

function HeartRatePrompt({ action, onDismiss }: { action: ReturnType<typeof homeAction>; onDismiss: () => void }) {
  const [leaving, setLeaving] = useState(false);
  return (
    <section className={leaving ? "rio-soft-card rio-hr-prompt is-leaving" : "rio-soft-card rio-hr-prompt"} aria-label="Heart rate">
      <h2>Add your heart rate</h2>
      <p>Resting and max heart rate set the zones on easy and threshold days.</p>
      <Link className={controlClass(action, "heart")} href="/heart-rate">
        Add heart rate
      </Link>
      <button
        type="button"
        className="rio-secondary"
        onClick={() => {
          window.sessionStorage.setItem(HR_PROMPT_KEY, "1");
          setLeaving(true);
          window.setTimeout(onDismiss, 240);
        }}
      >
        Not now
      </button>
    </section>
  );
}

function HomeMain({
  home,
  readOnly,
  showIntervals,
  action,
  reload,
}: {
  home: HomeResponse;
  readOnly: boolean;
  showIntervals: boolean;
  action: ReturnType<typeof homeAction>;
  reload: () => void;
}) {
  const season = home.season;
  const handle = String(home.athlete?.username || "").trim();
  const preferred = String(home.athlete?.prefs?.preferred || "").trim().replace(/\s+/g, " ");
  const name = preferred || handle;
  const greeting = homeGreeting(name);
  const planLine = homePlanTitle(name);

  if (home.broken) {
    return (
      <>
        <header className="rio-hero rio-home-hero">
          <p className="rio-hello-plan">{planLine}</p>
          <h1>Home</h1>
          <p className="rio-hello">{greeting}</p>
          <HomeCredit />
        </header>
        <p className="rio-empty">—</p>
      </>
    );
  }

  if (!season) {
    return (
      <>
        <header className="rio-hero rio-home-hero">
          <p className="rio-hello-plan">{planLine}</p>
          <h1>Home</h1>
          <p className="rio-hello">{greeting}</p>
          <HomeCredit />
        </header>
        {home.copy ? <p className="rio-note">{home.copy}</p> : null}
        <StretchLink today={home.today} />
        <Link className={`rio-home-generate ${controlClass(action, "generate")}`} href="/start">
          Generate season plan
        </Link>
      </>
    );
  }

  const todayWorkout = season.next?.date === home.today;
  const button = season.next ? raceDayButton(todayWorkout, season.next.template_id, season.next.race) : null;
  const showedPhase = Boolean(season.phase?.collapsed);
  const workoutIndex = `${showedPhase ? "02" : "01"}  /  ${button?.label ?? "Next workout"}`;
  const upcomingIndex = `${showedPhase ? "03" : "02"}  /  Next 3 days`;
  const panel = season.phase?.panel;
  const phaseTold = phaseSentence(panel?.focus, phaseText(season.view.phase));
  const dayLines = dayRoleSentences(panel?.days);

  return (
    <>
      {showIntervals ? <IntervalsHomeCard accountId={home.athlete.id} /> : null}
      <RaceDate home={home} readOnly={readOnly} onSaved={reload} />
      <header className="rio-hero rio-home-hero">
        <div className="rio-home-grid">
          <div className="rio-home-copy">
            <p className="rio-hello-plan">{planLine}</p>
            <div className="rio-hero-goal">
              <h1 className="rio-display">{headline(season.view.days_remaining, season.inputs.goal_time)}</h1>
              {readOnly ? null : (
                <Link className="rio-edit-goal" href="/settings#toc-profile">
                  Edit goal
                </Link>
              )}
            </div>
            <p className="rio-hello">{greeting}</p>
          </div>
          <div className="rio-hero-art">
            <TrackArt />
          </div>
        </div>
        <div className="rio-stat-row rio-stat-words">
          <Stat label="Phase" value={phaseStat(panel?.focus, phaseText(season.view.phase)) || "—"} />
          <Stat label="Last timed effort" value={markText(season.view.mark)} />
          <Stat label="This week" value={season.view.focus || "—"} />
          <Stat label="Progress" value={season.pace_status || "No runs yet"} />
        </div>
        <HomeZones weeks={home.zone_weeks} notes={home.zone_week_notes} week={season.view.mark?.week} />
        {home.hr_hint?.copy ? <p className="rio-hr-hint">{home.hr_hint.copy}</p> : null}
        <HomeCredit />
      </header>
      <RaceWeekCard
        key={`${home.race_week?.visible ? "1" : "0"}:${home.race_week?.goal_date ?? ""}:${home.race_week?.start_time ?? ""}:${(home.race_week?.items ?? []).map((item) => (item.ticked ? "1" : "0")).join("")}`}
        card={home.race_week}
        digest={season.digest || ""}
        readOnly={readOnly}
        onSaved={reload}
      />
      {season.notes.map((item) => (
        <Insight key={item.date} date={item.date} note={item.note} onDone={reload} />
      ))}
      <div className="rio-home-pair">
      {showedPhase && season.phase ? (
        <section className="rio-home-phase">
          <p className="rio-index rio-index-pad">01  /  Current phase</p>
          <Expander className="rio-phase-details" title={season.phase.phase_line || season.phase.collapsed || ""} defaultOpen>
            <div className="rio-phase-panel">
              {phaseTold ? <p className="rio-phase-sentence">{phaseTold}</p> : null}
              {panel?.headline && panel.headline !== (season.phase.phase_line || season.phase.collapsed) ? (
                <p className="rio-phase-headline">{panel.headline}</p>
              ) : null}
              {season.phase.phase_length || season.phase.season_week ? (
                <p className="rio-phase-facts">
                  {season.phase.phase_length ? <span>{season.phase.phase_length}</span> : null}
                  {season.phase.season_week ? <span>{season.phase.season_week}</span> : null}
                </p>
              ) : null}
              {panel?.focus && phaseSentence(panel.focus, "") !== phaseTold ? <p className="rio-phase-focus">{panel.focus}</p> : null}
              {panel?.days && panel.days.length > 0 ? (
                <ol className="rio-week-strip" aria-label="This week">
                  {panel.days.map((day) => (
                    <li key={`${day.short}-${day.role}`} className={`rio-week-chip is-${day.role || ""}`}>
                      <strong>{day.short}</strong>
                      <span>{roleWord(day.role)}</span>
                    </li>
                  ))}
                </ol>
              ) : null}
              {panel?.steps && panel.steps.length > 0 ? (
                <p className="rio-phase-progress">
                  {panel.steps.map((step, index) => (
                    <span key={step.label} className="rio-phase-step">
                      {index > 0 ? <span className="rio-phase-arrow">→</span> : null}
                      <em>{step.label}</em>
                      {step.text}
                    </span>
                  ))}
                </p>
              ) : null}
              {dayLines.length ? (
                <div className="rio-phase-days">
                  {dayLines.map((line) => (
                    <p key={line}>{line}</p>
                  ))}
                </div>
              ) : null}
              {panel?.marks ? <p className="rio-phase-caption">{panel.marks}</p> : null}
              {panel?.note ? <p className="rio-phase-caption">{sourceSentence(panel.note, showIntervals)}</p> : null}
            </div>
          </Expander>
        </section>
      ) : null}
      <section className={button?.tone === "race" ? "rio-home-today is-race" : "rio-home-today"}>
        <p className="rio-index">{workoutIndex}</p>
        {season.next && button ? (
          <>
            <WorkoutFacts
              card={season.next}
              title={button.label}
              showId={home.athlete.prefs.show_ids === true}
            />
            {button.tone === "race" ? (
              <section className="rio-race-card" aria-label="Race card">
                <RaceCard goal={season.next.race ?? season.race} today={season.next.race_today ?? season.race_today} />
              </section>
            ) : null}
            <Link
              className={controlClass(action, "workout", button.tone === "race")}
              href={`/session?date=${season.next.date || ""}`}
              onPointerDown={shareHero}
            >
              {button.label}
            </Link>
            {season.logging === "done" ? (
              <Watchless
                card={season.next}
                confirmAdapt={home.athlete.prefs.confirm_adapt === true}
                readOnly={readOnly}
                onSaved={reload}
              />
            ) : null}
            <SessionAdjust
              date={season.next.date || ""}
              templateId={season.next.template_id}
              quality={isHard(season.next)}
              actual={season.next.actual}
              reasonCodes={season.next.reason_codes}
              undo={season.undo}
              readOnly={readOnly}
              onSaved={reload}
            />
          </>
        ) : (
          <p className="rio-empty">No workout left in this plan.</p>
        )}
        <StretchLink today={home.today} />
      </section>
        <div className="rio-home-upcoming">
          <p className="rio-index rio-index-pad">{upcomingIndex}</p>
          <div className="rio-next3">
            {(season.next_days || []).map((day) => (
              <DayCard key={day.date} card={day} />
            ))}
          </div>
        </div>
      </div>
      <div className="rio-home-tail">
        {!showedPhase ? <p className="rio-index rio-index-pad">03  /  Open</p> : null}
        <Extras today={home.today} activities={season.activities} />
      </div>
    </>
  );
}

function RaceDate({
  home,
  readOnly,
  onSaved,
}: {
  home: HomeResponse;
  readOnly: boolean;
  onSaved: () => void;
}) {
  const notice = home.race_date;
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  if (!notice || (!notice.notice && !notice.fix)) return null;
  const label = notice.fix_label || "Fix my race date";
  return (
    <section className="rio-race-notice" aria-label="Race date">
      {notice.notice ? <p>{notice.notice}</p> : null}
      {notice.taper ? <p>{notice.taper}</p> : null}
      {notice.fix && !readOnly ? (
        <>
          {notice.fix_detail ? <p>{notice.fix_detail}</p> : null}
          <button
            type="button"
            className="rio-secondary"
            disabled={pending}
            onClick={() => {
              setPending(true);
              setError("");
              void api
                .fixRaceDate(home.season?.digest || "")
                .then(onSaved)
                .catch((caught) => {
                  setPending(false);
                  setError(caught instanceof ApiError ? caught.message : "The race date could not be fixed.");
                });
            }}
          >
            {label}
          </button>
        </>
      ) : null}
      {error ? <ErrorText>{error}</ErrorText> : null}
    </section>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rio-stat-tile">
      <p className="rio-mark-label">{label}</p>
      <p className="rio-stat-value">{value}</p>
    </div>
  );
}

function HomeZones({
  weeks,
  notes,
  week,
}: {
  weeks?: Record<string, { zone: number; name: string; seconds: number }[]>;
  notes?: Record<string, string>;
  week?: number;
}) {
  const rows = week != null ? weeks?.[String(week)] : undefined;
  const note = week != null ? notes?.[String(week)] : undefined;
  if (!rows?.length && !note) return null;
  return (
    <section className="rio-zone-breakdown" aria-label="Time in zone">
      {rows?.length ? (
        <>
          <p className="rio-mark-label">Time in zone</p>
          <ul className="rio-zone-list">
            {rows.map((row) => (
              <li key={row.zone}>
                <p className="rio-zone-name">
                  Zone {row.zone}
                  {row.name ? ` · ${row.name}` : ""}
                </p>
                <p className="rio-zone-bpm">
                  {Math.floor(Math.max(0, Math.round(row.seconds)) / 60)}:
                  {String(Math.max(0, Math.round(row.seconds)) % 60).padStart(2, "0")}
                </p>
              </li>
            ))}
          </ul>
        </>
      ) : null}
      {note ? <p className="rio-hr-fallback">{note}</p> : null}
    </section>
  );
}

function roleWord(role: string | undefined): string {
  if (role === "hard") return "Hard";
  if (role === "easy") return "Easy";
  if (role === "long") return "Long";
  if (role === "race") return "Race";
  if (role === "off") return "Off";
  return role || "";
}

function DayCard({ card }: { card: WorkoutCard }) {
  const work = card.template_id ? card.label || "—" : "Rest day";
  const line = workoutCardLine(card.day_of_week, work);
  const body = (
    <div className={`rio-mini ${edgeClass(work)}`}>
      <div className="rio-mini-dow">{card.day_of_week || "—"}</div>
      <PurposeTag purpose={card.purpose} />
      <WhyLines why={card.why_today} pace={card.pace_why} />
      <div className="rio-mini-date">{card.shown_date || card.date}</div>
      <div className="rio-mini-work">{work}</div>
      {line ? <p className="rio-card-line">{line}</p> : null}
      {card.prescription?.line ? <p className="rio-pace-line">{card.prescription.line}</p> : null}
      {card.prescription?.tolerance ? <p className="rio-pace-range">Target range {card.prescription.tolerance}</p> : null}
      {card.prescription?.block ? <p className="rio-pace-block">Block {card.prescription.block}</p> : null}
      <HeartPace heart={card.prescription?.heart} compact />
    </div>
  );
  if (!card.date) return body;
  return (
    <Link className="rio-hit" href={`/session?date=${card.date}`}>
      {body}
    </Link>
  );
}

function Insight({
  date,
  note,
  onDone,
}: {
  date: string;
  note: { headline?: string; body?: string; carry_forward?: string };
  onDone: () => void;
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
            .viewNote(date, note)
            .then(onDone)
            .catch((caught) => setError(caught instanceof ApiError ? caught.message : "That note could not be saved."));
        }}
      >
        Got it
      </button>
      {error ? <ErrorText>{error}</ErrorText> : null}
    </section>
  );
}

function Extras({
  today,
  activities,
}: {
  today: string;
  activities?: { date?: string; name?: string; id?: string; matched?: boolean; attribution?: string }[];
}) {
  const oldest = shiftDate(today, -13);
  const rows = (activities || []).filter(
    (row) => row.matched === false && typeof row.date === "string" && row.date >= oldest && row.date <= today,
  );
  if (!rows.length) return null;
  return (
    <section className="rio-extras">
      <p className="rio-mark-label">Extra sessions</p>
      {rows.map((row) => (
        <Link key={String(row.id || row.date)} className="rio-hit" href={`/session?activity=${row.id || ""}`}>
          <div className="rio-daycard">
            <div className="rio-mini-dow">{row.date ? weekday(row.date) : "Extra"}</div>
            <div className="rio-mini-date">{row.date}</div>
            <div className="rio-mini-work">{row.name || "Activity"}</div>
            {row.attribution ? <div className="rio-daycard-attribution">{row.attribution}</div> : null}
          </div>
        </Link>
      ))}
    </section>
  );
}

function shiftDate(iso: string, days: number): string {
  const day = new Date(`${iso}T12:00:00`);
  day.setDate(day.getDate() + days);
  return day.toISOString().slice(0, 10);
}

function weekday(iso: string): string {
  return ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"][
    new Date(`${iso}T12:00:00`).getDay()
  ];
}

function isHard(card: WorkoutCard): boolean {
  const day = card.day_of_week;
  const id = card.template_id || "";
  return (day === "Tuesday" || day === "Thursday") && Boolean(id) && !id.startsWith("aer_");
}

function Watchless({
  card,
  confirmAdapt,
  readOnly,
  onSaved,
}: {
  card: WorkoutCard;
  confirmAdapt: boolean;
  readOnly: boolean;
  onSaved: () => void;
}) {
  const [time, setTime] = useState("");
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [busy, setBusy] = useState(false);
  const queue = useRef(createSaveQueue<boolean>());
  const hard = isHard(card);
  const day = card.date || "";
  const saved = card.actual && card.actual.template_id === card.template_id ? card.actual : null;
  if (saved?.completed) {
    const parts = ["Completed"];
    if (saved.mark === "not_hitting") parts.push("Behind");
    if (saved.mark === "on_track") parts.push("On track");
    if (saved.mark === "smashing") parts.push("Ahead");
    if (saved.text) parts.push(saved.text);
    const text = parts.join(" · ");
    return (
      <p className="rio-week-meta">
        <ResultNumber text={text} mark={saved.mark} onceId={`${day}:${text}`} />
      </p>
    );
  }

  function send(missed: boolean) {
    if (readOnly || previewing()) return;
    const flight = queue.current.push(missed, "once", async (flag) => {
      setError("");
      try {
        const spoken = postelOutbound(time);
        await api.watchless({ date: day, outcome: "", time: spoken === null ? time : spoken, missed: flag });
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
    if (hard && confirmAdapt && time.trim()) {
      setPending(true);
      setError("");
      return;
    }
    void send(false);
  }

  return (
    <div className="rio-watchless">
      {saved?.missed ? <p className="rio-settings-note">Saved as couldn&apos;t finish. Finished after all? Tap Done.</p> : null}
      {hard ? <p className="rio-settings-note">A clock time is graded by the rules. Done with no time does not set a mark.</p> : null}
      {open ? (
        <>
          <label htmlFor="done-time">Time</label>
          <input id="done-time" placeholder="1:12.4" inputMode={numericInputMode("clock")} value={time} onChange={(event) => setTime(formatInputValue(event.target.value, "repClock"))} />
          <p className="rio-settings-note">Optional. One clock time, like 1:12.4. Leave it blank to finish without one.</p>
        </>
      ) : null}
      <div className="rio-done-row">
        <button type="button" className="rio-secondary" onClick={done} disabled={busy} aria-busy={busy}>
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
          <p className="rio-week-meta">Confirm this workout before the plan changes.</p>
          <button type="button" className="rio-secondary" onClick={() => send(false)} disabled={busy} aria-busy={busy}>
            Confirm
          </button>
          <button type="button" className="rio-secondary" onClick={() => setPending(false)}>
            Cancel
          </button>
        </div>
      ) : null}
      {error ? <ErrorText>{error}</ErrorText> : null}
    </div>
  );
}

