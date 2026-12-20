import type { Metadata } from "next";
import { MockBar, StateNav } from "../chrome";
import { toggleState, type QueryValue } from "../data";
import { HeartRateMock } from "../heart-panel";

export const metadata: Metadata = {
  title: "HR-A04 Heart rate opt-in · RIO",
  robots: { index: false, follow: false },
};

export const instant = false;

type Query = { state?: QueryValue };

export default async function Page({ searchParams }: { searchParams: Promise<Query> }) {
  const query = await searchParams;
  const state = toggleState(query.state);
  return (
    <div className="rio-hrm">
      <MockBar screen="HR-A04" role="email" />
      <main className="rio-hrm-main">
        <h1>Heart rate</h1>
        <p className="rio-hrm-lede">Save detailed heart-rate data starts off. This mockup does not store heart-rate data.</p>
        <StateNav
          label="Toggle state"
          items={[
            { href: "/mockups/hr-upgrade/hr-a04", label: "Off", current: state === "off" },
            { href: "/mockups/hr-upgrade/hr-a04?state=on", label: "On", current: state === "on" },
          ]}
        />
        <HeartRateMock key={state} initialOptIn={state === "on"} />
      </main>
    </div>
  );
}
