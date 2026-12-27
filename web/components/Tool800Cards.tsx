import type { Tool800Row } from "@/lib/tool-800";

const FIELDS: { label: string; value: (row: Tool800Row) => string }[] = [
  { label: "200", value: (row) => row.splits[0] },
  { label: "400", value: (row) => row.splits[1] },
  { label: "600", value: (row) => row.splits[2] },
  { label: "Finish", value: (row) => row.splits[3] },
  { label: "400 rough range", value: (row) => row.rough400 },
  { label: "600 rough range", value: (row) => row.rough600 },
  { label: "Call", value: (row) => row.call },
];

export function Tool800SplitCard({ row }: { row: Tool800Row }) {
  return (
    <article className="rio-tool-card">
      <p className="rio-tool-card-title">{row.clock}</p>
      <dl>
        {FIELDS.map((field) => (
          <div key={field.label}>
            <dt>{field.label}</dt>
            <dd>{field.value(row)}</dd>
          </div>
        ))}
      </dl>
    </article>
  );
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
