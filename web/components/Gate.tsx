"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { LoadingScreen } from "./LoadingScreen";
import { SplashContinueContext } from "./SplashContinue";
import { useAuth } from "@/lib/auth";
import { destinationAfterSignIn } from "@/lib/enter";
import { needsTerms } from "@/lib/legal";
import { TermsGate } from "./TermsGate";
import { splashMotion } from "@/lib/motion";
import { OPENING_LABEL, LOAD_TOO_LONG, gateCover, type GateVisit } from "@/lib/sign-in-loading";
import { AUTH_HARD_TIMEOUT_MS, AUTH_WAKE_HINT_MS, AUTH_WAKE_PAGE, useLoadDeadline, useSlowFlag } from "@/lib/skeleton";
import { ErrorText } from "./ErrorText";

const SPLASH_KEY = "rio_startup_seen";

function splashSkipped(): boolean {
  if (window.sessionStorage.getItem(SPLASH_KEY) === "1") return true;
  return new URLSearchParams(window.location.search).get("skip") === "1";
}

export function Gate({ children }: { children: ReactNode }) {
  const { status, athlete, refresh, termsRequired } = useAuth();
  const router = useRouter();
  const root = useRef<HTMLDivElement>(null);
  const [splash, setSplash] = useState(true);
  const [visit, setVisit] = useState<GateVisit>("first");
  const [booted, setBooted] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [seasonProblem, setSeasonProblem] = useState(false);
  const [timedOut, setTimedOut] = useState(false);
  const knownVisit: GateVisit = booted ? visit : "first";
  // Get started hides the homepage. A pending or unreachable check then needs the wake screen.
  const continued = !splash;
  const routed = seasonProblem ? "season" : gateCover(status, knownVisit, timedOut, continued);
  // Before the visit flag is read, the server HTML keeps the splash. The boot
  // script hides it for a returning visit, so the first paint is never a preloader.
  const held = !splash || (booted && routed !== "splash");
  const waiting =
    !seasonProblem &&
    (status === "in" || (booted && visit === "returning" && (status === "loading" || status === "out")));

  const expire = useCallback(() => setTimedOut(true), []);
  const waking = useSlowFlag(waiting && !timedOut, AUTH_WAKE_HINT_MS);
  useLoadDeadline(waiting && !timedOut, expire, AUTH_HARD_TIMEOUT_MS);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setVisit(splashSkipped() ? "returning" : "first");
    setBooted(true);
  }, []);

  useEffect(() => {
    if (!waiting) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setTimedOut(false);
    }
  }, [waiting]);

  useEffect(() => {
    if (status === "unreachable" || status === "loading") return;
    if (status === "out") {
      if (!splashSkipped()) return;
      if (window.sessionStorage.getItem(SPLASH_KEY) !== "1") {
        window.sessionStorage.setItem(SPLASH_KEY, "1");
      }
      router.replace("/sign-in?skip=1");
      return;
    }
    if (!athlete) return;
    if (needsTerms(athlete) || termsRequired) return;
    let live = true;
    void destinationAfterSignIn(athlete)
      .then((path) => {
        if (live) router.replace(path);
      })
      .catch(() => {
        if (live) setSeasonProblem(true);
      });
    return () => {
      live = false;
    };
  }, [status, athlete, router, attempt, termsRequired]);

  useEffect(() => {
    if (held) return;
    const node = root.current;
    if (!node) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const seen = window.sessionStorage.getItem("rio-splash-motion") === "1";
    const motion = splashMotion(seen, reduce);
    if (motion === "quiet") node.classList.add("is-quiet");
    if (motion === "enter") node.classList.add("is-entering");
    window.sessionStorage.setItem("rio-splash-motion", "1");
  }, [held]);

  const onContinue = () => {
    window.sessionStorage.setItem(SPLASH_KEY, "1");
    setSplash(false);
    if (status === "out") router.replace("/sign-in?skip=1");
  };

  const openingClass = [
    "rio-opening-screen",
    booted && routed === "opening" ? "is-on" : "",
    booted && routed !== "opening" ? "is-off" : "",
  ]
    .filter(Boolean)
    .join(" ");

  let cover: ReactNode = null;
  if (routed === "wake") {
    cover = (
      <div className="rio-gate-wake">
        <LoadingScreen label="Starting the server" onRetry={() => void refresh()} />
      </div>
    );
  } else if (routed === "season") {
    cover = (
      <div className="rio-gate-retry">
        <ErrorText>The season could not be loaded.</ErrorText>
        <button
          type="button"
          className="rio-primary"
          onClick={() => {
            setSeasonProblem(false);
            setAttempt((current) => current + 1);
          }}
        >
          Retry
        </button>
      </div>
    );
  } else if (routed === "retry") {
    cover = (
      <div className="rio-gate-retry">
        <ErrorText>{LOAD_TOO_LONG}</ErrorText>
        <button
          type="button"
          className="rio-primary"
          onClick={() => {
            setTimedOut(false);
            if (status === "in") setAttempt((current) => current + 1);
            else void refresh();
          }}
        >
          Try again
        </button>
      </div>
    );
  }

  if (status === "in" && (needsTerms(athlete) || termsRequired)) {
    return <TermsGate />;
  }

  return (
    <>
      <SplashContinueContext.Provider value={onContinue}>
        <div className={held ? "rio-splash is-held" : "rio-splash"} ref={root} inert={held ? true : undefined}>
          {children}
        </div>
      </SplashContinueContext.Provider>
      <div className={openingClass} role="status" aria-live="polite" aria-busy={routed === "opening"}>
        <span className="rio-spin" aria-hidden="true" />
        <p className="rio-wait">{waking ? AUTH_WAKE_PAGE : OPENING_LABEL}</p>
      </div>
      {cover}
    </>
  );
}
