"use client";

import { useEffect, useState } from "react";
import { ApiError, api } from "@/lib/api";
import { PACE_COPY, paceVisible } from "@/lib/pace-chart";
import type { PaceCharts } from "@/lib/types";
import { EasyPaceChart } from "./EasyPaceChart";
import { MarksChart } from "./MarksChart";
import { RepTargetChart } from "./RepTargetChart";

/** Activity pace section. A 404 (flag off) draws nothing and raises no error. */
export function PaceSection() {
  const [body, setBody] = useState<PaceCharts | null>(null);

  useEffect(() => {
    let live = true;
    void api
      .paceCharts()
      .then((next) => {
        if (live) setBody(next);
      })
      .catch((caught: unknown) => {
        if (!live) return;
        if (caught instanceof ApiError) return;
      });
    return () => {
      live = false;
    };
  }, []);

  if (!body || !paceVisible(body)) return null;
  const points = Array.isArray(body.points) ? body.points : [];
  const weeks = Array.isArray(body.weeks) ? body.weeks : [];
  const targets = Array.isArray(body.targets) ? body.targets : undefined;
  return (
    <section className="rio-pace" aria-label={PACE_COPY.section}>
      <p className="rio-mark-label">{PACE_COPY.section}</p>
      <MarksChart weeks={weeks} />
      <RepTargetChart points={points} targets={targets} />
      <EasyPaceChart points={points} targets={targets} />
    </section>
  );
}
