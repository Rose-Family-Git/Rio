"use client";

import { useEffect, useState, type ReactNode } from "react";
import { seasonRecap } from "@/lib/api";
import { phaseLine, seasonWeekLabel } from "@/lib/plan";
import {
  currentPlanWeek,
  recapSummaryLines,
  recapWeekRows,
  recapWeekStatus,
  type RecapWeekRow,
} from "@/lib/recap-lines";
import type { PlanWeek, RecapReport } from "@/lib/types";

/** A plan phase the recap route accepts. Anything else leaves the query off. */
export function recapPhase(value: string | null | undefined): number | undefined {
  if (!value || !/^[1-8]$/.test(value)) return undefined;
  return Number(value);
}

function partOf(body: RecapReport, part: "block" | "season") {
  return part === "block" ? body.block : body.season;
}

function WeekFields({ row }: { row: RecapWeekRow }) {
  return (
    <>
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
    </>
  );
}

function WeekRow({ row }: { row: RecapWeekRow }) {
  return (
    <article className="rio-recap-week" data-week={row.week}>
      <p className="rio-recap-week-num">Week {row.week}</p>
      <WeekFields row={row} />
    </article>
  );
}

function CompactWeekRow({
  row,
  phase,
  current,
}: {
  row: RecapWeekRow;
  phase: string;
  current: boolean;
}) {
  const [open, setOpen] = useState(current);
  const panelId = `rio-recap-week-${row.week}`;
  return (
    <article className="rio-recap-week rio-week-compact" data-week={row.week}>
      <button
        type="button"
        className="rio-week-compact-toggle"
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        onClick={() => setOpen((value) => !value)}
      >
        <span className="rio-week-compact-name">{seasonWeekLabel(row.week)}</span>
        {phase ? <span className="rio-week-compact-phase">{phase}</span> : null}
        {current ? <span className="rio-phase-this">Now</span> : null}
        <span className="rio-week-compact-status">{recapWeekStatus(row)}</span>
        <span className={open ? "rio-chevron is-open" : "rio-chevron"} aria-hidden="true" />
      </button>
      {open ? (
        <div className="rio-week-compact-body" id={panelId}>
          <WeekFields row={row} />
        </div>
      ) : null}
    </article>
  );
}

/** Block or season recap from GET /seasons/current/recap, as summary lines and week rows. */
export function RecapLines({
  part,
  phase,
  weekFallback,
  weeksLayout = "cards",
  weeks,
}: {
  part: "block" | "season";
  phase?: number;
  weekFallback?: ReactNode;
  weeksLayout?: "cards" | "compact";
  weeks?: PlanWeek[];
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
  const compact = weeksLayout === "compact";
  const openWeek = currentPlanWeek(weeks);
  const phaseByWeek = new Map((weeks || []).map((item) => [item.week, phaseLine(item.phase) || `Phase ${item.phase}`]));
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
          <div className={compact ? "rio-recap-weeks rio-week-compact-list" : "rio-recap-weeks"}>
            {rows.map((row) =>
              compact ? (
                <CompactWeekRow
                  key={row.week}
                  row={row}
                  phase={phaseByWeek.get(row.week) || ""}
                  current={openWeek === row.week}
                />
              ) : (
                <WeekRow key={row.week} row={row} />
              ),
            )}
          </div>
        ) : null}
      </section>
      {rows.length === 0 ? weekFallback : null}
    </>
  );
}
