"use client";

import { useRef, useState } from "react";
import { Tool800SplitCard } from "@/components/Tool800Cards";
import { parseTool800Clock, tool800RowFromTenths, type Tool800Row } from "@/lib/tool-800";
import { numericInputMode, sanitizeNumeric } from "@/lib/numeric-input";

const BAD_TIME = "Enter an 800 time from 1:30.0 through 4:10.0, with tenths if you have them.";

/** Custom 800 lookup. The static table stays on the page when this script does not run. */
export function Tool800Lookup() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [value, setValue] = useState("");
  const [row, setRow] = useState<Tool800Row | null>(null);
  const [error, setError] = useState("");

  function typedTime(): string {
    return sanitizeNumeric(inputRef.current?.value ?? value, "clock");
  }

  return (
    <form
      className="rio-tool-lookup"
      onSubmit={(event) => {
        event.preventDefault();
        const typed = typedTime();
        setValue(typed);
        const tenths = parseTool800Clock(typed);
        if (tenths == null) {
          setRow(null);
          setError(BAD_TIME);
          return;
        }
        setError("");
        setRow(tool800RowFromTenths(tenths));
      }}
    >
      <label htmlFor="tool-800-time">Your 800 time</label>
      <input
        ref={inputRef}
        id="tool-800-time"
        name="time"
        inputMode={numericInputMode("clock")}
        autoComplete="off"
        placeholder="2:02.9"
        defaultValue=""
        onChange={(event) => {
          const next = sanitizeNumeric(event.target.value, "clock");
          if (event.target.value !== next) event.target.value = next;
          setValue(next);
        }}
      />
      <button type="submit" className="rio-secondary">
        Show splits
      </button>
      {error ? <p className="rio-tool-lookup-error">{error}</p> : null}
      {row ? (
        <>
          <table className="rio-tool-table rio-tool-custom">
            <caption>Race splits for {row.clock}.</caption>
            <thead>
              <tr>
                <th scope="col">800</th>
                <th scope="col">200</th>
                <th scope="col">400</th>
                <th scope="col">600</th>
                <th scope="col">Finish</th>
                <th scope="col">400 rough range</th>
                <th scope="col">600 rough range</th>
                <th scope="col">Call</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">{row.clock}</th>
                <td>{row.splits[0]}</td>
                <td>{row.splits[1]}</td>
                <td>{row.splits[2]}</td>
                <td>{row.splits[3]}</td>
                <td>{row.rough400}</td>
                <td>{row.rough600}</td>
                <td>{row.call}</td>
              </tr>
            </tbody>
          </table>
          <div className="rio-tool-custom-card">
            <Tool800SplitCard row={row} />
          </div>
        </>
      ) : null}
    </form>
  );
}
