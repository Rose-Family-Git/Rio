"use client";

import { useEffect, useState } from "react";
import { activitySource } from "./activity-source";
import { intervalsProbe } from "./intervals-client";

export type ShownSource = {
  showIntervals: boolean;
  intervalsConnected: boolean;
};

const CLOSED: ShownSource = { showIntervals: false, intervalsConnected: false };

/** Closed until the status read returns. A 404 keeps Strava copy. */
export function useActivitySource(enabled = true): ShownSource {
  const [shown, setShown] = useState<ShownSource>(CLOSED);
  useEffect(() => {
    if (!enabled) return;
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
  }, [enabled]);
  return shown;
}
