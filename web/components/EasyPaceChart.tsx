"use client";

import { easySeries, PACE_COPY, secondsFigure } from "@/lib/pace-chart";
import type { PacePoint, PaceTarget } from "@/lib/types";
import { SecondsPaceChart } from "./SecondsPaceChart";

export function EasyPaceChart({ points, targets }: { points: PacePoint[]; targets?: PaceTarget[] }) {
  const series = easySeries(points, targets || []);
  const figure = secondsFigure(series.actuals, series.prescribed);
  if (!figure) return null;
  return <SecondsPaceChart title={`${PACE_COPY.easy} · ${PACE_COPY.unit}`} figure={figure} className="rio-pace-easy" />;
}
