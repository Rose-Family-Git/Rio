"use client";

import { PACE_COPY, repSeries, secondsFigure } from "@/lib/pace-chart";
import type { PacePoint, PaceTarget } from "@/lib/types";
import { SecondsPaceChart } from "./SecondsPaceChart";

export function RepTargetChart({ points, targets }: { points: PacePoint[]; targets?: PaceTarget[] }) {
  const series = repSeries(points, targets || []);
  const figure = secondsFigure(series.actuals, series.prescribed);
  if (!figure) return null;
  return <SecondsPaceChart title={`${PACE_COPY.reps} · ${PACE_COPY.unit}`} figure={figure} className="rio-pace-reps" />;
}
