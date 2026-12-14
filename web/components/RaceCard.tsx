import { raceSplitTables } from "@/lib/race-day";
import type { RaceSplits } from "@/lib/types";

/** Goal splits, and today's 800 when that line is different. */
export function RaceCard({ goal, today }: { goal?: RaceSplits | null; today?: RaceSplits | null }) {
  const tables = raceSplitTables(goal, today);
  if (!tables.length) return <p className="rio-note">—</p>;
  return (
    <div className="rio-race-card-body">
      {tables.map((table) => (
        <div key={table.caption}>
          <p className="rio-mark-label">{table.caption}</p>
          <dl className="rio-race-splits">
            {table.marks.map((mark) => (
              <div key={`${table.caption}-${mark.label}`}>
                <dt>{mark.label}</dt>
                <dd>{mark.clock}</dd>
              </div>
            ))}
          </dl>
          {table.call ? <p className="rio-race-call">{table.call}</p> : null}
        </div>
      ))}
    </div>
  );
}
