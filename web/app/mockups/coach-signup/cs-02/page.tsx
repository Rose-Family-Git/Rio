import type { Metadata } from "next";
import { MockBar } from "../chrome";
import { SAMPLE_REQUEST, requestFromQuery, type QueryValue } from "../data";

export const metadata: Metadata = {
  title: "CS-02 Pending approval · RIO",
  robots: { index: false, follow: false },
};

// The summary comes from the query. Block so the typed request is in the first HTML.
export const instant = false;

type PendingQuery = {
  name?: QueryValue;
  team?: QueryValue;
  goals?: QueryValue;
};

export default async function Page({ searchParams }: { searchParams: Promise<PendingQuery> }) {
  const query = await searchParams;
  const request = requestFromQuery(query) ?? SAMPLE_REQUEST;
  return (
    <div className="rio-cs">
      <MockBar screen="CS-02" role="applicant" />
      <main className="rio-cs-main">
        <h1>Request submitted</h1>
        <p className="rio-cs-lede">Your coach request was submitted and is waiting for admin approval.</p>
        <p>This account stays an athlete account until an admin approves it.</p>
        <section className="rio-cs-card">
          <h2>Submitted request</h2>
          <p>Name: {request.name}</p>
          {request.team ? <p>Team or club: {request.team}</p> : null}
          <p>Coaching goals and background: {request.goals}</p>
        </section>
        <p>The admin has been emailed about this request.</p>
      </main>
    </div>
  );
}
