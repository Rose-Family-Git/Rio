"use client";

import { usePathname } from "next/navigation";
import { createContext, Suspense, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { api, clearClientSession, forgetReads, refreshSession, type SessionView } from "./api";
import { isTool800Path } from "./tool-800";
import { SKELETON_MAX_MS } from "./skeleton";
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
    }, SKELETON_MAX_MS);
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
  setAthlete,
  setStatus,
  refresh,
}: {
  generationRef: { current: number };
  setAthlete: (athlete: Athlete | null) => void;
  setStatus: (status: Status) => void;
  refresh: () => Promise<Athlete | null>;
}) {
  const pathname = usePathname();

  useEffect(() => {
    // The free 800 table sends nothing. Skip the session read on that page.
    if (isTool800Path(pathname)) return;
    // The cookie lives on the API host, so the session is read in the browser.
    // A free Render wake can outlast one attempt. Retry once before staying on the wake screen.
    // A later refresh() bumps the generation so this read cannot overwrite a Google return.
    let live = true;
    let timer = 0;
    let tries = 0;
    const id = ++generationRef.current;
    const run = () => {
      void probeWithCeiling().then((next) => {
        if (!live || id !== generationRef.current) return;
        if (next.status === "unreachable" && tries < 1) {
          tries += 1;
          setAthlete(null);
          setStatus("unreachable");
          timer = window.setTimeout(run, 2000);
          return;
        }
        setAthlete(next.athlete);
        setStatus(next.status);
      });
    };
    run();
    const onShow = (event: PageTransitionEvent) => {
      if (!event.persisted) return;
      if (isTool800Path(window.location.pathname)) return;
      // Back can restore the previous runner's screen from the page cache.
      forgetReads();
      setAthlete(null);
      setStatus("loading");
      void refresh();
    };
    window.addEventListener("pageshow", onShow);
    return () => {
      live = false;
      window.clearTimeout(timer);
      window.removeEventListener("pageshow", onShow);
    };
  }, [pathname, generationRef, refresh, setAthlete, setStatus]);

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
        <SessionProbe generationRef={generation} setAthlete={setAthlete} setStatus={setStatus} refresh={refresh} />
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
