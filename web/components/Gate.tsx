"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { LoadingScreen } from "./LoadingScreen";
import { SplashContinueContext } from "./SplashContinue";
import { useAuth } from "@/lib/auth";
import { destinationAfterSignIn } from "@/lib/enter";
import { OPENING_LABEL, LOAD_TOO_LONG, gateCover, type GateVisit } from "@/lib/sign-in-loading";
import { useLoadDeadline } from "@/lib/skeleton";
import { ErrorText, LoadError } from "./ErrorText";

const SPLASH_KEY = "rio_startup_seen";

function splashSkipped(): boolean {
  if (window.sessionStorage.getItem(SPLASH_KEY) === "1") return true;
  return new URLSearchParams(window.location.search).get("skip") === "1";
}

export function Gate({ children }: { children: ReactNode }) {
  const { status, athlete, refresh } = useAuth();
  const router = useRouter();
  const root = useRef<HTMLDivElement>(null);
  const [splash, setSplash] = useState(true);
  const [visit, setVisit] = useState<GateVisit>("first");
  const [booted, setBooted] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [seasonProblem, setSeasonProblem] = useState(false);
  const [timedOut, setTimedOut] = useState(false);
  const knownVisit: GateVisit = booted ? visit : "first";
  const routed = seasonProblem ? "season" : gateCover(status, knownVisit, timedOut);
  // Before the visit flag is read, the server HTML keeps the splash. The boot
  // script hides it for a returning visit, so the first paint is never a preloader.
  const held = !splash || (booted && routed !== "splash");
  const waiting =
    !seasonProblem &&
    (status === "in" || (booted && visit === "returning" && (status === "loading" || status === "out")));

  const expire = useCallback(() => setTimedOut(true), []);
  useLoadDeadline(waiting && !timedOut, expire);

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
  }, [status, athlete, router, attempt]);

  useEffect(() => {
    if (held) return;
    const node = root.current;
    if (!node) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const fine = window.matchMedia("(pointer: fine)").matches;
    const seen = window.sessionStorage.getItem("rio-splash-motion") === "1";
    if (reduce) node.classList.add("is-quiet");
    else if (!seen) node.classList.add("is-entering");
    window.sessionStorage.setItem("rio-splash-motion", "1");
    if (reduce || !fine) return;
    const photo = node.querySelector<HTMLElement>(".rio-splash-photo");
    const move = (event: PointerEvent) => {
      const x = (event.clientX / window.innerWidth - 0.5) * 16;
      const y = (event.clientY / window.innerHeight - 0.5) * 16;
      const position = `calc(70% + ${x}px) calc(50% + ${y}px)`;
      node.style.backgroundPosition = position;
      if (photo) photo.style.objectPosition = position;
    };
    window.addEventListener("pointermove", move);
    return () => window.removeEventListener("pointermove", move);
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
    cover = <LoadingScreen label="Starting the server" onRetry={() => void refresh()} />;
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
        <LoadError
          message={LOAD_TOO_LONG}
          onRetry={() => {
            setTimedOut(false);
            if (status === "in") setAttempt((current) => current + 1);
            else void refresh();
          }}
        />
      </div>
    );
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
        <p className="rio-wait">{OPENING_LABEL}</p>
      </div>
      {cover}
    </>
  );
}
