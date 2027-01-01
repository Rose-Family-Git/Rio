"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Tool800Tiles } from "@/components/Tool800Cards";
import { parseTool800Clock, tool800RowFromTenths, type Tool800Row } from "@/lib/tool-800";
import { numericInputMode } from "@/lib/numeric-input";
import { formatInputValue } from "@/lib/formatted-input";

const BAD_TIME = "Enter an 800 time from 1:30.0 through 4:10.0, with tenths if you have them.";

/** Live 800 lookup. Splits appear as soon as the typed clock is valid. */
export function Tool800Lookup() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [value, setValue] = useState("");
  const [row, setRow] = useState<Tool800Row | null>(null);
  const [error, setError] = useState("");
  const [glow, setGlow] = useState(false);

  function apply(typed: string) {
    setValue(typed);
    if (!typed.trim()) {
      setRow(null);
      setError("");
      setGlow(false);
      return;
    }
    const tenths = parseTool800Clock(typed);
    if (tenths == null) {
      setRow(null);
      setError(BAD_TIME);
      setGlow(false);
      return;
    }
    setError("");
    setRow(tool800RowFromTenths(tenths));
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    setGlow(!reduce);
  }

  useEffect(() => {
    const typed = formatInputValue(inputRef.current?.value ?? "", "race800");
    if (typed) apply(typed);
  }, []);

  useEffect(() => {
    if (!glow) return;
    const timer = window.setTimeout(() => setGlow(false), 160);
    return () => window.clearTimeout(timer);
  }, [glow]);

  return (
    <form
      className="rio-tool-card-live rio-glass"
      onSubmit={(event) => {
        event.preventDefault();
        apply(formatInputValue(inputRef.current?.value ?? value, "race800"));
      }}
    >
      <h1>800 splits</h1>
      <label htmlFor="tool-800-time">GOAL 800M</label>
      <input
        ref={inputRef}
        id="tool-800-time"
        name="time"
        inputMode={numericInputMode("clock")}
        autoComplete="off"
        placeholder="2:02.9"
        defaultValue=""
        aria-label="Goal 800m"
        onChange={(event) => {
          const next = formatInputValue(event.target.value, "race800");
          if (event.target.value !== next) event.target.value = next;
          apply(next);
        }}
      />
      {error ? <p className="rio-tool-lookup-error">{error}</p> : null}
      <div className={glow ? "rio-tool-lap is-glow" : "rio-tool-lap"} aria-hidden="true">
        <span>0M</span>
        <span>200M</span>
        <span>400M</span>
        <span>600M</span>
        <span>800M</span>
      </div>
      <Tool800Tiles row={row} />
      <p>
        <Link className="rio-tool-plan" href="/create-account">
          Build a full 800m plan →
        </Link>
      </p>
    </form>
  );
}
