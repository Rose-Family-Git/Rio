"use client";

import { usePathname } from "next/navigation";
import { createContext, Suspense, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { api, clearClientSession, forgetReads, refreshSession, type SessionView } from "./api";
import { isTool800Path } from "./tool-800";
import { AUTH_HARD_TIMEOUT_MS } from "./skeleton";
import { clearTermsRequired, subscribeTermsRequired, termsAreRequired } from "./terms-flag";
import type { Athlete } from "./types";

type Status = "loading" | "in" | "out" | "unreachable";

type AuthValue = {
  status: Status;
  athlete: Athlete | null;
  termsRequired: boolean;
  refresh: () => Promise<Athlete | null>;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthValue | null>(null);

function probeWithCeiling(): Promise<SessionView> {
  return new Promise((resolve) => {
    let settled = false;
    const timer = window.setTimeout(() => {
      if (settled) return;
      settled = true;
      resolve({ athlete: null, status: "unreachable" });
    }, AUTH_HARD_TIMEOUT_MS);
    void refreshSession().then((next) => {
      if (settled) return;
      settled = true;
      window.clearTimeout(timer);
      resolve(next);
    });
  });
}

/**
 * The session read lives here, under Suspense, because usePathname in the
 * root layout can suspend on a dynamic route. The free 800 table skips it.
 */
function SessionProbe({
  generationRef,
  applySession,
  refresh,
}: {
  generationRef: { current: number };
  applySession: (athlete: Athlete | null, status: Status) => void;
  refresh: () => Promise<Athlete | null>;
}) {
  const pathname = usePathname();
  const started = useRef(false);
  const skippedTool = useRef(false);
  const liveRef = useRef(true);
  const timerRef = useRef(0);

  useEffect(() => {
    liveRef.current = true;
    const onShow = (event: PageTransitionEvent) => {
      if (!event.persisted) return;
      if (isTool800Path(window.location.pathname)) return;
      // Back can restore the previous runner's screen from the page cache.
      forgetReads();
      applySession(null, "loading");
      void refresh();
    };
    window.addEventListener("pageshow", onShow);
    return () => {
      liveRef.current = false;
      window.clearTimeout(timerRef.current);
      window.removeEventListener("pageshow", onShow);
    };
  }, [refresh, applySession]);

  useEffect(() => {
    // The free 800 table sends nothing. Skip the session read on that page.
    if (isTool800Path(pathname)) {
      skippedTool.current = true;
      return;
    }
    if (started.current && !skippedTool.current) return;
    started.current = true;
    skippedTool.current = false;
    // The cookie lives on the API host, so the session is read in the browser.
    // A free Render wake can outlast one attempt. Retry once before staying on the wake screen.
    // A later refresh() bumps the generation so this read cannot overwrite a Google return.
    // Pathname changes must not abort this first read: a cleanup on navigation
    // left signed-in pages on the skeleton.
    let tries = 0;
    const id = ++generationRef.current;
    const run = () => {
      void probeWithCeiling().then((next) => {
        if (!liveRef.current || id !== generationRef.current) return;
        if (next.status === "unreachable" && tries < 1) {
          tries += 1;
          applySession(null, "unreachable");
          timerRef.current = window.setTimeout(run, 2000);
          return;
        }
        applySession(next.athlete, next.status);
      });
    };
    run();
  }, [pathname, generationRef, refresh, applySession]);


  return null;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [athlete, setAthlete] = useState<Athlete | null>(null);
  const [termsFlag, setTermsFlag] = useState(false);
  const generation = useRef(0);
  const termsRequired = athlete?.legal_accepted === false || termsFlag;

  const applySession = useCallback((nextAthlete: Athlete | null, nextStatus: Status) => {
    setAthlete(nextAthlete);
    setStatus(nextStatus);
    if (nextAthlete?.legal_accepted === true) clearTermsRequired();
    setTermsFlag(nextAthlete?.legal_accepted === false || termsAreRequired());
  }, []);

  const refresh = useCallback(async (): Promise<Athlete | null> => {
    const id = ++generation.current;
    const next = await probeWithCeiling();
    if (id !== generation.current) return next.athlete;
    applySession(next.athlete, next.status);
    return next.athlete;
  }, [applySession]);

  const signOut = useCallback(async () => {
    generation.current += 1;
    clearClientSession();
    clearTermsRequired();
    try {
      await api.signOut();
    } catch {
      /* A failed sign-out still leaves this screen. */
    }
    setAthlete(null);
    setStatus("out");
    setTermsFlag(false);
  }, []);

  useEffect(() => {
    return subscribeTermsRequired(() => {
      setTermsFlag(termsAreRequired());
      if (termsAreRequired()) void refresh();
    });
  }, [refresh]);

  const value = useMemo(
    () => ({ status, athlete, termsRequired, refresh, signOut }),
    [status, athlete, termsRequired, refresh, signOut],
  );

  return (
    <AuthContext.Provider value={value}>
      <Suspense fallback={null}>
        <SessionProbe generationRef={generation} applySession={applySession} refresh={refresh} />
      </Suspense>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) {
    throw new Error("AuthProvider is missing");
  }
  return value;
}
