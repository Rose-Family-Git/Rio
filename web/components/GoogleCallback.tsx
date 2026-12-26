"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { LoadingScreen } from "./LoadingScreen";
import { LoadError } from "./ErrorText";
import { afterSignIn, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { destinationAfterSignIn, warmDestinationReads } from "@/lib/enter";
import { clearGoogleReturn, takeGoogleReturn } from "@/lib/google-auth";
import { LOAD_TOO_LONG, SIGNING_IN_LABEL } from "@/lib/sign-in-loading";
import { useLoadDeadline } from "@/lib/skeleton";

export function GoogleCallback() {
  const router = useRouter();
  const { refresh } = useAuth();
  const started = useRef(false);
  const [timedOut, setTimedOut] = useState(false);
  const expire = useCallback(() => setTimedOut(true), []);
  useLoadDeadline(!timedOut, expire);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const back = takeGoogleReturn(window.location.search, window.location.hash);
    if (window.location.search || window.location.hash) {
      window.history.replaceState({}, "", "/auth/callback");
    }
    const fail = (key: "google-failed" | "session-stuck") => {
      clearGoogleReturn();
      router.replace(`/sign-in?note=${key}`);
    };
    if (back.error || !back.code) {
      fail("google-failed");
      return;
    }
    void (async () => {
      try {
        const finished = await api.googleFinish(back.code, back.flow);
        const signedIn = await refresh();
        const stuck = afterSignIn(signedIn);
        if (stuck) {
          fail("session-stuck");
          return;
        }
        warmDestinationReads(signedIn);
        clearGoogleReturn();
        if (finished.needs_username) {
          router.replace("/username");
          return;
        }
        router.replace(await destinationAfterSignIn(signedIn!));
      } catch (caught) {
        fail("google-failed");
      }
    })();
  }, [refresh, router]);

  if (timedOut) {
    return (
      <div className="rio-opening-screen is-on">
        <LoadError message={LOAD_TOO_LONG} onRetry={() => router.replace("/sign-in")} />
      </div>
    );
  }
  return <LoadingScreen label={SIGNING_IN_LABEL} spin />;
}
