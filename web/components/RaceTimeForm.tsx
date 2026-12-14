"use client";

import { useState } from "react";
import { ErrorText } from "./ErrorText";
import { raceTimeText } from "@/lib/calendar-race";
import { commitRaceTime, maskRaceTime } from "@/lib/time-mask";

/** The 800 clock. Shown on the race day and after it. */
export function RaceTimeForm({
  date,
  stored,
  busy,
  problem,
  onSave,
}: {
  date: string;
  stored: string;
  busy: boolean;
  problem: string;
  onSave: (time: string) => void;
}) {
  const [time, setTime] = useState(stored);
  const [local, setLocal] = useState("");

  const save = () => {
    const read = raceTimeText(time);
    if ("error" in read) {
      setLocal(read.error);
      return;
    }
    setTime(read.text);
    setLocal("");
    onSave(read.text);
  };

  return (
    <form
      className="rio-race-time"
      aria-label="Race time"
      data-testid="race-time-form"
      data-date={date}
      onSubmit={(event) => {
        event.preventDefault();
        save();
      }}
    >
      <p className="rio-mark-label">Race time</p>
      <p className="rio-note">{date}</p>
      <label className="rio-stack" htmlFor="race-time">
        The time you ran, like 2:02.00.
        <input
          id="race-time"
          inputMode="decimal"
          autoComplete="off"
          value={time}
          onChange={(event) => setTime(maskRaceTime(event.target.value))}
          onBlur={() => setTime((value) => commitRaceTime(value))}
        />
      </label>
      <ErrorText>{local || problem}</ErrorText>
      <button type="submit" className="rio-primary" disabled={busy}>
        Save time
      </button>
    </form>
  );
}
