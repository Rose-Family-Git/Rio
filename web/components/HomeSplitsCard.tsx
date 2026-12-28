"use client";

import { useState } from "react";
import { PREVIEW_BAD_TIME, goalSplitPreview, parsePreviewClock } from "@/lib/preview-800";

const DEFAULT_GOAL = "2:00.0";
const DEFAULT_TENTHS = parsePreviewClock(DEFAULT_GOAL);
if (DEFAULT_TENTHS == null) throw new Error("default 800 goal is not a clock");
const DEFAULT_SPLITS = goalSplitPreview(DEFAULT_TENTHS);

const MARKS = [
  { key: "split200", label: "200M" },
  { key: "split400", label: "400M" },
  { key: "split600", label: "600M" },
  { key: "finish", label: "FINISH" },
] as const;

/** Signed-out race-day splits. Server HTML includes the 2:00.0 default. */
export function HomeSplitsCard() {
  const [goal, setGoal] = useState(DEFAULT_GOAL);
  const [splits, setSplits] = useState(DEFAULT_SPLITS);
  const empty = goal.trim() === "";
  const parsed = parsePreviewClock(goal);
  const invalid = !empty && parsed == null;

  return (
    <>
      <p className="rio-idea2-kicker">RACE-DAY SPLITS</p>
      <p>200m, 400m, and 600m splits for your goal 800.</p>
      <label className="rio-idea2-goal" htmlFor="home-splits-goal">
        Goal 800m
        <input
          id="home-splits-goal"
          inputMode="decimal"
          autoComplete="off"
          value={goal}
          aria-invalid={invalid ? true : undefined}
          aria-describedby={invalid ? "home-splits-goal-error" : undefined}
          onChange={(event) => {
            const next = event.target.value;
            setGoal(next);
            const tenths = parsePreviewClock(next);
            if (tenths != null) setSplits(goalSplitPreview(tenths));
          }}
        />
      </label>
      {invalid ? (
        <p id="home-splits-goal-error" className="rio-idea2-splits-error">
          {PREVIEW_BAD_TIME}
        </p>
      ) : null}
      <ol className="rio-idea2-marks" aria-live="polite">
        {MARKS.map((mark) => (
          <li key={mark.key} data-reveal="mark">
            <span className="rio-idea2-mark-label">{mark.label}</span>
            <span className="rio-idea2-mark-value">{splits[mark.key]}</span>
          </li>
        ))}
      </ol>
    </>
  );
}
