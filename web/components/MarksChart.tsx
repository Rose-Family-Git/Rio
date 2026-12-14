"use client";

import { marksFigure, PACE_COPY } from "@/lib/pace-chart";
import type { PaceWeek } from "@/lib/types";

export function MarksChart({ weeks }: { weeks: PaceWeek[] }) {
  const figure = marksFigure(weeks);
  if (!figure) return null;
  const title = PACE_COPY.marks;
  return (
    <div className="rio-pace-chart rio-pace-marks">
      <p className="rio-mark-label">{title}</p>
      <svg className="rio-pace-line" viewBox={`0 0 ${figure.width} ${figure.height}`} role="img" aria-label={title}>
        <title>{title}</title>
        <line className="rio-pace-axis" x1={figure.left} y1={figure.top} x2={figure.left} y2={figure.bottom} strokeWidth="1.25" />
        <line className="rio-pace-axis" x1={figure.left} y1={figure.bottom} x2={figure.right} y2={figure.bottom} strokeWidth="1.25" />
        {figure.guides.map((guide) => (
          <line key={guide.y} className="rio-pace-guide" x1={figure.left} y1={guide.y} x2={figure.right} y2={guide.y} strokeWidth="1" />
        ))}
        {figure.dots.map((dot) => (
          <circle key={`${dot.week}-${dot.mark}`} className={`rio-pace-mark rio-pace-mark-${dot.mark}`} cx={dot.x} cy={dot.y} r="5">
            <title>{dot.label}</title>
          </circle>
        ))}
        {figure.yLabels.map((label) => (
          <text key={label.text} x={label.x} y={label.y} textAnchor={label.anchor} dominantBaseline="middle" fontSize="13">
            {label.text}
          </text>
        ))}
        {figure.xLabels.map((label) => (
          <text key={`x-${label.text}-${label.x}`} x={label.x} y={label.y} textAnchor={label.anchor} fontSize="13">
            {label.text}
          </text>
        ))}
      </svg>
    </div>
  );
}
