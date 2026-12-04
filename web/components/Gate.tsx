"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { PageSkeleton } from "./PageSkeleton";
import { LoadingScreen } from "./LoadingScreen";
import { SplashContinueContext } from "./SplashContinue";
import { useAuth } from "@/lib/auth";
import { destinationAfterSignIn } from "@/lib/enter";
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
  const [attempt, setAttempt] = useState(0);
  const [seasonProblem, setSeasonProblem] = useState(false);
  const [authTimedOut, setAuthTimedOut] = useState(false);
  const held = status === "loading" || status === "in" || status === "unreachable" || seasonProblem || !splash;

  const expireAuth = useCallback(() => setAuthTimedOut(true), []);
  useLoadDeadline(status === "loading", expireAuth);

  useEffect(() => {
    if (status !== "loading") {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setAuthTimedOut(false);
    }
  }, [status]);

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

  let cover: ReactNode = null;
  if (held) {
    if (status === "unreachable") {
      cover = <LoadingScreen label="Starting the server" onRetry={() => void refresh()} />;
    } else if (seasonProblem) {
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
    } else if (status === "in") {
      // Signed-in `/` must not paint the grey Home skeleton while the route is chosen.
      cover = null;
    } else if (status === "loading" && authTimedOut) {
      cover = (
        <LoadError
          message="This page took too long to load."
          onRetry={() => {
            setAuthTimedOut(false);
            void refresh();
          }}
        />
      );
    } else {
      cover = <PageSkeleton variant="home" />;
    }
  }

  return (
    <>
      <SplashContinueContext.Provider value={onContinue}>
        <div className={held ? "rio-splash is-held" : "rio-splash"} ref={root} inert={held ? true : undefined}>
          {children}
        </div>
      </SplashContinueContext.Provider>
      {cover}
    </>
  );
}
