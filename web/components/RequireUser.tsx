"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { LoadingScreen } from "./LoadingScreen";
import { PageSkeleton } from "./PageSkeleton";
import { LoadError } from "./ErrorText";
import { useAuth } from "@/lib/auth";
import { needsTerms } from "@/lib/legal";
import { AUTH_HARD_TIMEOUT_MS, useLoadDeadline, useMountDeadline } from "@/lib/skeleton";
import { TermsGate } from "./TermsGate";

export function RequireUser({
  children,
  title,
  range,
  variant = "cards",
  pageClass,
  pendingNav = false,
}: {
  children: React.ReactNode;
  title?: string;
  range?: string;
  variant?: "home" | "cards" | "calendar";
  pageClass?: string;
  pendingNav?: boolean;
}) {
  const { status, athlete, refresh, termsRequired } = useAuth();
  const router = useRouter();
  const [timedOut, setTimedOut] = useState(false);
  const waiting = status !== "in" && status !== "out" && status !== "unreachable";
  const expire = useCallback(() => setTimedOut(true), []);
  useLoadDeadline(waiting, expire, AUTH_HARD_TIMEOUT_MS);
  useMountDeadline(expire, AUTH_HARD_TIMEOUT_MS);

  useEffect(() => {
    if (status === "in" || status === "out") {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setTimedOut(false);
    }
  }, [status]);

  useEffect(() => {
    if (status === "out") router.replace("/sign-in");
  }, [status, router]);

  if (status === "in" && (needsTerms(athlete) || termsRequired)) {
    return <TermsGate />;
  }
  if (status !== "in" && status !== "out") {
    if (status === "unreachable") {
      return <LoadingScreen label="Starting the server" onRetry={() => void refresh()} />;
    }
    if (timedOut) {
      return (
        <LoadError
          message="This page took too long to load."
          onRetry={() => {
            setTimedOut(false);
            void refresh();
          }}
        />
      );
    }
    return <PageSkeleton title={title} range={range} variant={variant} pageClass={pageClass} pending={pendingNav} />;
  }
  if (status !== "in") {
    return <PageSkeleton title={title} range={range} variant={variant} pageClass={pageClass} pending={pendingNav} />;
  }
  return children;
}
