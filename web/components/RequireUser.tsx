"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { LoadingScreen } from "./LoadingScreen";
import { PageSkeleton } from "./PageSkeleton";
import { LoadError } from "./ErrorText";
import { useAuth } from "@/lib/auth";
import { useLoadDeadline } from "@/lib/skeleton";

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
  const { status, refresh } = useAuth();
  const router = useRouter();
  const [timedOut, setTimedOut] = useState(false);
  const waiting = status !== "in" && status !== "out" && status !== "unreachable";
  const expire = useCallback(() => setTimedOut(true), []);
  useLoadDeadline(waiting, expire);

  useEffect(() => {
    if (!waiting) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setTimedOut(false);
    }
  }, [waiting]);

  useEffect(() => {
    if (status === "out") router.replace("/sign-in");
  }, [status, router]);

  if (status === "unreachable") {
    return <LoadingScreen label="Starting the server" onRetry={() => void refresh()} />;
  }
  // Wait until the session is known. A signed-out visit, or Back after Log out,
  // must not paint the previous runner or fire their data reads.
  if (status !== "in") {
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
  return children;
}
