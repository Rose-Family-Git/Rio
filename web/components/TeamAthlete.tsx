"use client";

import type { ReactNode } from "react";
import { formatDate } from "@/lib/plan";
import {
  HEALTH_OFF,
  areaLabel,
  blockLabel,
  flagLabels,
  levelLabel,
  markText,
  regionName,
  repTables,
  runsThisWeek,
  severityLabel,
  weekBounds,
  weekTitle,
  type CoachAthlete,
  type CoachHealth,
  type RosterAthlete,
} from "@/lib/team-home";

/** The right side of layout C: rep tables, runs this week, and Health. */
export function TeamAthlete({
  athlete,
  detail,
  pending,
  known,
  failed,
  onRetry,
  units,
  today,
  dateFormat,
  actions,
}: {
  athlete: RosterAthlete | null;
  detail: CoachAthlete | null;
  pending: boolean;
  known: boolean;
  failed?: boolean;
  onRetry?: () => void;
  units: string;
  today: string;
  dateFormat: string;
  actions?: ReactNode;
}) {
  const name = detail?.display_name || athlete?.display_name || "Athlete";
  const mark = markText(detail?.mark ?? athlete?.mark);
  const flags = flagLabels(detail?.flags || athlete?.flags);
  const tables = repTables(detail?.reps, units, dateFormat);
  const bounds = weekBounds(today);
  const runs = runsThisWeek(detail?.runs, today, units, dateFormat);
  const healthOn = detail?.share?.health === true && detail.health != null;
  const week = bounds ? weekTitle(bounds.start, bounds.end, dateFormat) : "";

  return (
    <div className="rio-team-detail" data-testid="team-athlete">
      <header className="rio-team-athlete-head">
        <h2>{athlete || detail ? name : "No athlete selected"}</h2>
        {athlete || detail ? <p className="rio-team-mark">{mark}</p> : null}
        {flags.length ? <p className="rio-team-flags">{flags.join(" · ")}</p> : null}
      </header>
      {actions}

      <section aria-labelledby="team-reps-heading" data-testid="team-reps">
        <h3 id="team-reps-heading" className="rio-section">
          Reps
        </h3>
        {pending ? <p className="rio-wait">Loading</p> : null}
        {!pending && failed ? <LoadFailed onRetry={onRetry} /> : null}
        {!pending && !failed && known && tables.length === 0 ? <p className="rio-empty">No reps recorded yet.</p> : null}
        {tables.map((table) => (
          <div key={table.key} className="rio-team-block">
            <p className="rio-mark-label">
              {table.when} · {table.title} · {table.mark}
            </p>
            <div className="rio-table-wrap">
              <table className="rio-laps">
                <caption className="rio-sr">
                  {table.when} · {table.title}
                </caption>
                <thead>
                  <tr>
                    <th>Rep</th>
                    <th>Target</th>
                    <th>Actual</th>
                    <th>Rest</th>
                  </tr>
                </thead>
                <tbody>
                  {table.rows.map((row) => (
                    <tr key={`${table.key}-${row.rep}`}>
                      <td>{row.rep}</td>
                      <td>{row.target}</td>
                      <td>{row.actual}</td>
                      <td>{row.rest}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ))}
      </section>

      <section aria-labelledby="team-runs-heading" data-testid="team-runs">
        <h3 id="team-runs-heading" className="rio-section">
          Runs this week
        </h3>
        {week ? <p className="rio-note">{week}</p> : null}
        {pending ? <p className="rio-wait">Loading</p> : null}
        {!pending && failed ? <LoadFailed onRetry={onRetry} /> : null}
        {!pending && !failed && known && runs.length === 0 ? <p className="rio-empty">No runs this week.</p> : null}
        {!pending && !failed && runs.length > 0 ? (
          <div className="rio-table-wrap">
            <table className="rio-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Distance</th>
                  <th>Time</th>
                  <th>Pace</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((row) => (
                  <tr key={`${row.date}-${row.distance}-${row.time}`}>
                    <td>{row.date}</td>
                    <td>{row.distance}</td>
                    <td>{row.time}</td>
                    <td>{row.pace}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </section>

      <section aria-labelledby="team-health-heading" data-testid="team-health">
        <h3 id="team-health-heading" className="rio-section">
          Health
        </h3>
        {pending ? <p className="rio-wait">Loading</p> : null}
        {!pending && failed ? <LoadFailed onRetry={onRetry} /> : null}
        {!pending && !failed && known && !healthOn ? (
          <ul className="rio-team-health-off">
            {HEALTH_OFF.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        ) : null}
        {!pending && !failed && healthOn && detail?.health ? <HealthOn health={detail.health} dateFormat={dateFormat} /> : null}
      </section>
    </div>
  );
}

function LoadFailed({ onRetry }: { onRetry?: () => void }) {
  return (
    <div className="rio-load-error">
      <p className="rio-empty">Couldn&apos;t load</p>
      {onRetry ? (
        <button type="button" className="rio-secondary" onClick={onRetry}>
          Try again
        </button>
      ) : null}
    </div>
  );
}

function HealthOn({ health, dateFormat }: { health: CoachHealth; dateFormat: string }) {
  const heart = health.heart_rate;
  return (
    <div className="rio-team-health">
      <div>
        <p className="rio-mark-label">Heart rate</p>
        {heart?.no_monitor ? <p className="rio-note">No heart-rate monitor.</p> : null}
        <p className="rio-note">
          Resting {bpm(heart?.resting_hr)} · Max {bpm(heart?.max_hr)}
        </p>
        {heart?.zones && heart.zones.length > 0 ? (
          <div className="rio-table-wrap">
            <table className="rio-table">
              <thead>
                <tr>
                  <th>Zone</th>
                  <th>Name</th>
                  <th>BPM</th>
                </tr>
              </thead>
              <tbody>
                {heart.zones.map((zone, index) => (
                  <tr key={`${zone.zone ?? "zone"}-${index}`}>
                    <td>{zone.zone ?? "—"}</td>
                    <td>{zone.name || "—"}</td>
                    <td>
                      {zone.low_bpm ?? "—"}–{zone.high_bpm ?? "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>
      <div>
        <p className="rio-mark-label">Injuries</p>
        {health.injury_areas.length === 0 ? <p className="rio-empty">—</p> : null}
        {health.injury_areas.length > 0 ? (
          <ul>
            {health.injury_areas.map((area) => (
              <li key={area.area_id}>
                {areaLabel(area.area_id)} · {levelLabel(area.level)}
              </li>
            ))}
          </ul>
        ) : null}
      </div>
      <div>
        <p className="rio-mark-label">Recovery routines</p>
        {health.injury_completions.length === 0 ? <p className="rio-empty">—</p> : null}
        {health.injury_completions.length > 0 ? (
          <ul>
            {health.injury_completions.map((row) => (
              <li key={`${row.done_on}-${row.block_id}`}>
                {formatDate(row.done_on, dateFormat)} · {blockLabel(row.block_id)}
              </li>
            ))}
          </ul>
        ) : null}
      </div>
      <div>
        <p className="rio-mark-label">Sore spots</p>
        {health.sore_spots.length === 0 ? <p className="rio-empty">—</p> : null}
        {health.sore_spots.length > 0 ? (
          <ul>
            {health.sore_spots.map((spot) => (
              <li key={`${spot.region}-${spot.started_on}`}>
                {regionName(spot.region)}
                {severityLabel(spot.severity) ? ` · ${severityLabel(spot.severity)}` : ""}
                {spot.cleared ? " · Cleared" : ""}
              </li>
            ))}
          </ul>
        ) : null}
      </div>
    </div>
  );
}

function bpm(value: number | null | undefined): string {
  return typeof value === "number" ? String(value) : "—";
}
