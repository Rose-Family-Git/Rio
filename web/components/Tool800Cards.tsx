import type { Tool800Row } from "@/lib/tool-800";

const LABELS = ["200M", "400M", "600M", "FINISH"] as const;

export function Tool800Tiles({ row }: { row: Tool800Row | null }) {
  const values = row ? row.splits : (["—", "—", "—", "—"] as const);
  return (
    <div className="rio-tool-tiles" aria-live="polite">
      {LABELS.map((label, index) => (
        <article key={label} className="rio-tool-tile">
          <p className="rio-tool-tile-label">{label}</p>
          <p className="rio-tool-tile-value">{values[index]}</p>
        </article>
      ))}
    </div>
  );
}

export function Tool800SplitCard({ row }: { row: Tool800Row }) {
  return <Tool800Tiles row={row} />;
}

export function Tool800Cards({ rows }: { rows: readonly Tool800Row[] }) {
  return (
    <div className="rio-tool-cards">
      {rows.map((row) => (
        <Tool800SplitCard key={row.seconds} row={row} />
      ))}
    </div>
  );
}
