import type { Metadata } from "next";
import { MockBar, StateNav } from "../chrome";
import { privacyState, type QueryValue } from "../data";
import { PrivacyMock } from "../privacy-panel";

export const metadata: Metadata = {
  title: "HR-A05 Settings Privacy · RIO",
  robots: { index: false, follow: false },
};

export const instant = false;

type Query = { state?: QueryValue };

export default async function Page({ searchParams }: { searchParams: Promise<Query> }) {
  const query = await searchParams;
  const state = privacyState(query.state);
  return (
    <div className="rio-hrm">
      <MockBar screen="HR-A05" role="email" />
      <main className="rio-hrm-main">
        <h1>Settings</h1>
        <p className="rio-hrm-lede">Data & privacy holds the same heart-rate toggle and Delete my HR data. This mockup does not store data.</p>
        <StateNav
          label="Privacy state"
          items={[
            { href: "/mockups/hr-upgrade/hr-a05", label: "Off", current: state === "off" },
            { href: "/mockups/hr-upgrade/hr-a05?state=on", label: "On", current: state === "on" },
            { href: "/mockups/hr-upgrade/hr-a05?state=confirm", label: "Delete confirm", current: state === "confirm" },
            { href: "/mockups/hr-upgrade/hr-a05?state=deleted", label: "Deleted", current: state === "deleted" },
          ]}
        />
        <PrivacyMock key={state} initial={state} />
      </main>
    </div>
  );
}
