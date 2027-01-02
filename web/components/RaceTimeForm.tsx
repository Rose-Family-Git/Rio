"use client";

import { useState } from "react";
import { ErrorText } from "./ErrorText";
import { raceTimeText } from "@/lib/calendar-race";
import {
  KEEP_MY_PLAN,
  RACE_VS_PLAN,
  SPLIT_MARKS,
  SPLITS_HINT,
  readRaceSplits,
} from "@/lib/race-vs-plan";
import { commitRaceTime } from "@/lib/time-mask";
import { numericInputMode } from "@/lib/numeric-input";
import { formatInputValue } from "@/lib/formatted-input";

/** The 800 clock, with optional splits, on the race day and after it. */
export function RaceTimeForm({
  date,
  stored,
  busy,
  problem,
  gap,
  keep,
  onSave,
  onKeep,
}: {
  date: string;
  stored: string;
  busy: boolean;
  problem: string;
  gap: string;
  keep: boolean;
  onSave: (time: string, splits: string[] | null) => void;
  onKeep: () => void;
}) {
  const [time, setTime] = useState(stored);
  const [splits, setSplits] = useState(["", "", "", ""]);
  const [local, setLocal] = useState("");

  const save = () => {
    const read = raceTimeText(time);
    if ("error" in read) {
      setLocal(read.error);
      return;
    }
    const typed = readRaceSplits(splits);
    if ("error" in typed) {
      setLocal(typed.error);
      return;
    }
    setTime(read.text);
    setLocal("");
    onSave(read.text, typed.splits);
  };

  return (
    <form
      className="rio-race-time"
      aria-label={RACE_VS_PLAN}
      data-testid="race-time-form"
      data-date={date}
      onSubmit={(event) => {
        event.preventDefault();
        save();
      }}
    >
      <p className="rio-mark-label" data-testid="race-vs-plan">
        {RACE_VS_PLAN}
      </p>
      <p className="rio-note">{date}</p>
      <label className="rio-stack" htmlFor="race-time">
        The time you ran, like 2:02.00.
        <input
          id="race-time"
          inputMode={numericInputMode("clock")}
          autoComplete="off"
          value={time}
          onChange={(event) => setTime(formatInputValue(event.target.value, "race800"))}
          onBlur={() => setTime((value) => commitRaceTime(value))}
        />
      </label>
      <fieldset className="rio-race-splits">
        <legend>Splits</legend>
        <p className="rio-note">{SPLITS_HINT}</p>
        {SPLIT_MARKS.map((meters, index) => (
          <label key={meters} className="rio-stack" htmlFor={`race-split-${meters}`}>
            {meters} m
            <input
              id={`race-split-${meters}`}
              inputMode={numericInputMode("clock")}
              autoComplete="off"
              value={splits[index] ?? ""}
              onChange={(event) => {
                const next = splits.slice();
                next[index] = formatInputValue(event.target.value, "repClock");
                setSplits(next);
              }}
            />
          </label>
        ))}
      </fieldset>
      {gap ? (
        <p className="rio-race-gap" data-testid="race-gap-line">
          {gap}
        </p>
      ) : null}
      <ErrorText>{local || problem}</ErrorText>
      <button type="submit" className="rio-primary" disabled={busy}>
        Save time
      </button>
      {keep ? (
        <button type="button" className="rio-secondary" data-testid="race-keep" disabled={busy} onClick={onKeep}>
          {KEEP_MY_PLAN}
        </button>
      ) : null}
    </form>
  );
}
