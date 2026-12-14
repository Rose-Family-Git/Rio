"use client";

import { useEffect, useState } from "react";
import { seasonRecap } from "@/lib/api";
import type { RecapReport } from "@/lib/types";

const HIDDEN = /\b(?:score|probability|readiness|strava)\b/i;

/** A plan phase the recap route accepts. Anything else leaves the query off. */
export function recapPhase(value: string | null | undefined): number | undefined {
  if (!value || !/^[1-8]$/.test(value)) return undefined;
  return Number(value);
}

function linesOf(body: RecapReport, part: "block" | "season"): string[] {
  const source = part === "block" ? body.block?.lines : body.season?.lines;
  if (!Array.isArray(source)) return [];
  const kept: string[] = [];
  for (const line of source) {
    if (typeof line !== "string" || line === "") continue;
    if (HIDDEN.test(line)) continue;
    kept.push(line);
  }
  return kept;
}

/** Block or season lines from GET /seasons/current/recap, in the order the read returned them. */
export function RecapLines({ part, phase }: { part: "block" | "season"; phase?: number }) {
  const [lines, setLines] = useState<string[] | null>(null);

  useEffect(() => {
    let live = true;
    seasonRecap(part === "block" ? phase : undefined)
      .then((body) => {
        if (live) setLines(linesOf(body, part));
      })
      .catch(() => {
        if (live) setLines([]);
      });
    return () => {
      live = false;
    };
  }, [part, phase]);

  if (!lines || lines.length === 0) return null;
  return (
    <section className={part === "block" ? "rio-block-recap" : "rio-season-recap"} data-testid={part === "block" ? "block-recap" : "season-recap"}>
      <ul>
        {lines.map((line, index) => (
          <li key={`${index}:${line}`}>{line}</li>
        ))}
      </ul>
    </section>
  );
}
