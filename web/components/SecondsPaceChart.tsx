"use client";

import { PACE_COPY, type SecondsFigure } from "@/lib/pace-chart";

/** Shared SVG for rep times and easy seconds. No chart library. */
export function SecondsPaceChart({
  title,
  figure,
  className,
}: {
  title: string;
  figure: SecondsFigure;
  className: string;
}) {
  const showActual = figure.actuals.length > 0;
  const showTarget = figure.targets.length > 0;
  return (
    <div className={`rio-pace-chart ${className}`}>
      <p className="rio-mark-label">{title}</p>
      <svg className="rio-pace-line" viewBox={`0 0 ${figure.width} ${figure.height}`} role="img" aria-label={title}>
        <title>{title}</title>
        <line className="rio-pace-axis" x1={figure.left} y1={figure.top} x2={figure.left} y2={figure.bottom} strokeWidth="1.25" />
        <line className="rio-pace-axis" x1={figure.left} y1={figure.bottom} x2={figure.right} y2={figure.bottom} strokeWidth="1.25" />
        {figure.guides.map((guide) => (
          <line key={guide.y} className="rio-pace-guide" x1={figure.left} y1={guide.y} x2={figure.right} y2={guide.y} strokeWidth="1" />
        ))}
        {figure.targetLine ? (
          <polyline className="rio-pace-target" points={figure.targetLine} fill="none" strokeWidth="2" strokeDasharray="5 4" />
        ) : null}
        {figure.actualLine ? <polyline className="rio-pace-actual" points={figure.actualLine} fill="none" strokeWidth="2" /> : null}
        {figure.targets.map((dot, index) => (
          <circle key={`t-${dot.date}-${index}`} className="rio-pace-target-dot" cx={dot.x} cy={dot.y} r="3.5">
            <title>{dot.label}</title>
          </circle>
        ))}
        {figure.actuals.map((dot, index) => (
          <circle key={`a-${dot.date}-${index}`} className="rio-pace-actual-dot" cx={dot.x} cy={dot.y} r="4.5">
            <title>{dot.label}</title>
          </circle>
        ))}
        {figure.yLabels.map((label) => (
          <text key={`y-${label.text}`} x={label.x} y={label.y} textAnchor={label.anchor} dominantBaseline="middle" fontSize="13">
            {label.text}
          </text>
        ))}
        {figure.xLabels.map((label) => (
          <text key={`x-${label.text}-${label.x}`} x={label.x} y={label.y} textAnchor={label.anchor} fontSize="13">
            {label.text}
          </text>
        ))}
      </svg>
      {showTarget ? (
        <p className="rio-pace-key">
          {showActual ? <span className="rio-pace-key-actual">{PACE_COPY.actual}</span> : null}
          <span className="rio-pace-key-target">{PACE_COPY.target}</span>
        </p>
      ) : null}
    </div>
  );
}
