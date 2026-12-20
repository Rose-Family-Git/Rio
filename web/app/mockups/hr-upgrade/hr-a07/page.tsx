import type { Metadata } from "next";
import { MockBar, StateNav } from "../chrome";
import { lthrMode, one, type QueryValue } from "../data";
import { HeartRateMock } from "../heart-panel";

export const metadata: Metadata = {
  title: "HR-A07 LTHR zones · RIO",
  robots: { index: false, follow: false },
};

export const instant = false;

type Query = { mode?: QueryValue; runner?: QueryValue };

export default async function Page({ searchParams }: { searchParams: Promise<Query> }) {
  const query = await searchParams;
  const mode = lthrMode(query.mode);
  const lthrOnly = one(query.runner) === "lthr-only";
  return (
    <div className="rio-hrm">
      <MockBar screen="HR-A07" role={lthrOnly ? "lthr-only" : "email"} />
      <main className="rio-hrm-main">
        <h1>Heart rate</h1>
        <p className="rio-hrm-lede">
          Zone mode starts on Resting + max HR (Karvonen). Threshold HR (LTHR) can save with LTHR alone. The zone numbers are fake examples.
        </p>
        <StateNav
          label="LTHR state"
          items={[
            { href: "/mockups/hr-upgrade/hr-a07", label: "Karvonen", current: mode === "karvonen" && !lthrOnly },
            { href: "/mockups/hr-upgrade/hr-a07?mode=lthr", label: "LTHR 170", current: mode === "lthr" && !lthrOnly },
            { href: "/mockups/hr-upgrade/hr-a07?mode=lthr-165", label: "LTHR 165", current: mode === "lthr-165" },
            {
              href: "/mockups/hr-upgrade/hr-a07?mode=lthr&runner=lthr-only",
              label: "LTHR-only",
              current: lthrOnly,
            },
            { href: "/mockups/hr-upgrade/hr-a07?mode=switch", label: "Switch prompt", current: mode === "switch" },
          ]}
        />
        <HeartRateMock
          key={`${mode}-${lthrOnly ? "only" : "pair"}`}
          initialMode={mode}
          lthrOnly={lthrOnly}
          customEdges={mode === "switch"}
        />
      </main>
    </div>
  );
}
