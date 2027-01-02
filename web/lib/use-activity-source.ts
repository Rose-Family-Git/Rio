"use client";

import { useEffect, useState } from "react";
import { activitySource } from "./activity-source";
import { useAuth } from "./auth";
import { intervalsProbe } from "./intervals-client";

export type ShownSource = {
  showIntervals: boolean;
  intervalsConnected: boolean;
};

const CLOSED: ShownSource = { showIntervals: false, intervalsConnected: false };

/** Closed until the status read returns. A 404 shows no hub. */
export function useActivitySource(enabled = true): ShownSource {
  const { athlete } = useAuth();
  const [shown, setShown] = useState<ShownSource>(CLOSED);
  useEffect(() => {
    if (!enabled) return;
    if (athlete?.intervals_configured === false) return;
    let live = true;
    intervalsProbe()
      .then((probe) => {
        if (!live) return;
        const source = activitySource(probe);
        setShown({
          showIntervals: source.showIntervals,
          intervalsConnected: probe.configured === true && probe.connected,
        });
      })
      .catch(() => {
        if (live) setShown(CLOSED);
      });
    return () => {
      live = false;
    };
  }, [enabled, athlete?.intervals_configured]);
  return shown;
}
