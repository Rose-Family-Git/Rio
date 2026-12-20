import type { Metadata } from "next";
import { MockBar, StateNav } from "../chrome";
import { suggestState, type QueryValue } from "../data";
import { HeartRateMock } from "../heart-panel";

export const metadata: Metadata = {
  title: "HR-A08 Suggestion card · RIO",
  robots: { index: false, follow: false },
};

export const instant = false;

type Query = { state?: QueryValue };

export default async function Page({ searchParams }: { searchParams: Promise<Query> }) {
  const query = await searchParams;
  const state = suggestState(query.state);
  return (
    <div className="rio-hrm">
      <MockBar screen="HR-A08" role="lthr-only" />
      <main className="rio-hrm-main">
        <h1>Heart rate</h1>
        <p className="rio-hrm-lede">
          A suggestion changes nothing unless the runner presses a button. Use and Keep mine are the same size and weight.
        </p>
        <StateNav
          label="Suggestion state"
          items={[
            { href: "/mockups/hr-upgrade/hr-a08", label: "Shown", current: state === "shown" },
            { href: "/mockups/hr-upgrade/hr-a08?state=accepted", label: "Accepted", current: state === "accepted" },
            { href: "/mockups/hr-upgrade/hr-a08?state=kept", label: "Kept", current: state === "kept" },
            { href: "/mockups/hr-upgrade/hr-a08?state=dismissed", label: "Dismissed", current: state === "dismissed" },
          ]}
        />
        <HeartRateMock key={state} initialMode="lthr" lthrOnly suggestion={state} />
      </main>
    </div>
  );
}
