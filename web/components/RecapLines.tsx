"use client";

import { useEffect, useState, type ReactNode } from "react";
import { seasonRecap } from "@/lib/api";
import { recapSummaryLines, recapWeekRows, type RecapWeekRow } from "@/lib/recap-lines";
import type { RecapReport } from "@/lib/types";

/** A plan phase the recap route accepts. Anything else leaves the query off. */
export function recapPhase(value: string | null | undefined): number | undefined {
  if (!value || !/^[1-8]$/.test(value)) return undefined;
  return Number(value);
}

function partOf(body: RecapReport, part: "block" | "season") {
  return part === "block" ? body.block : body.season;
}

function WeekRow({ row }: { row: RecapWeekRow }) {
  return (
    <article className="rio-recap-week" data-week={row.week}>
      <p className="rio-recap-week-num">Week {row.week}</p>
      {row.unknown ? <p className="rio-recap-week-unknown">Week {row.week}: no results recorded yet.</p> : null}
      {row.unknown ? null : row.completed ? (
        <p className="rio-recap-week-field">
          <span>Completed</span> {row.completed}
        </p>
      ) : null}
      {!row.unknown && row.marks ? (
        <p className="rio-recap-week-field">
          <span>Marks</span> {row.marks}
        </p>
      ) : null}
      {!row.unknown && row.volume ? (
        <p className="rio-recap-week-field">
          <span>Volume</span> {row.volume}
        </p>
      ) : null}
      {!row.unknown && row.next ? (
        <p className="rio-recap-week-field">
          <span>Next</span> {row.next}
        </p>
      ) : null}
      {row.wentWell.length ? (
        <p className="rio-recap-week-field">
          <span>Went well</span> {row.wentWell.join(" ")}
        </p>
      ) : null}
      {row.toWatch.length ? (
        <p className="rio-recap-week-field">
          <span>To watch</span> {row.toWatch.join(" ")}
        </p>
      ) : null}
    </article>
  );
}

/** Block or season recap from GET /seasons/current/recap, as summary lines and week rows. */
export function RecapLines({
  part,
  phase,
  weekFallback,
}: {
  part: "block" | "season";
  phase?: number;
  weekFallback?: ReactNode;
}) {
  const [summary, setSummary] = useState<string[] | null>(null);
  const [rows, setRows] = useState<RecapWeekRow[] | null>(null);

  useEffect(() => {
    let live = true;
    seasonRecap(part === "block" ? phase : undefined)
      .then((body) => {
        if (!live) return;
        const piece = partOf(body, part);
        setSummary(recapSummaryLines(piece));
        setRows(recapWeekRows(piece, part === "season"));
      })
      .catch(() => {
        if (!live) return;
        setSummary([]);
        setRows([]);
      });
    return () => {
      live = false;
    };
  }, [part, phase]);

  if (!summary || !rows) return null;
  if (summary.length === 0 && rows.length === 0) return weekFallback ?? null;
  return (
    <>
      <section className={part === "block" ? "rio-block-recap" : "rio-season-recap"} data-testid={part === "block" ? "block-recap" : "season-recap"}>
        {summary.length ? (
          <div className="rio-recap-summary">
            {summary.map((line, index) => (
              <p key={`${index}:${line}`}>{line}</p>
            ))}
          </div>
        ) : null}
        {rows.length ? (
          <div className="rio-recap-weeks">
            {rows.map((row) => (
              <WeekRow key={row.week} row={row} />
            ))}
          </div>
        ) : null}
      </section>
      {rows.length === 0 ? weekFallback : null}
    </>
  );
}
