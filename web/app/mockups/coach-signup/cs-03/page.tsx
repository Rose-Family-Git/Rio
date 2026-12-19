import type { Metadata } from "next";
import { MockBar, QueueNav } from "../chrome";
import { queueView, type QueryValue } from "../data";
import { RequestQueue } from "./queue";

export const metadata: Metadata = {
  title: "CS-03 Coach requests · RIO",
  robots: { index: false, follow: false },
};

// The queue state comes from the query. Block so the chosen state is in the first HTML.
export const instant = false;

type QueueQuery = { view?: QueryValue };

export default async function Page({ searchParams }: { searchParams: Promise<QueueQuery> }) {
  const query = await searchParams;
  const view = queueView(query.view);
  return (
    <div className="rio-cs">
      <MockBar screen="CS-03" role="admin" />
      <main className="rio-cs-main">
        <h1>Coach requests</h1>
        <p className="rio-cs-lede">Pending coach applications. Approve and Decline change this preview only.</p>
        <QueueNav view={view} />
        <RequestQueue key={view} view={view} />
      </main>
    </div>
  );
}
