import type { Metadata } from "next";
import { MockBar, StateNav } from "../chrome";
import { gateRole, type GateRole, type QueryValue } from "../data";
import { TermsGateMock } from "./gate";

export const metadata: Metadata = {
  title: "HR-A03 Before you start · RIO",
  robots: { index: false, follow: false },
};

export const instant = false;

type Query = { role?: QueryValue };

const ROLE_FOR_BAR: Record<GateRole, "google" | "existing" | "username"> = {
  google: "google",
  existing: "existing",
  username: "username",
  reprompt: "existing",
};

export default async function Page({ searchParams }: { searchParams: Promise<Query> }) {
  const query = await searchParams;
  const role = gateRole(query.role);
  return (
    <div className="rio-hrm">
      <MockBar screen="HR-A03" role={ROLE_FOR_BAR[role]} />
      <main className="rio-hrm-main">
        <StateNav
          label="Gate state"
          items={[
            { href: "/mockups/hr-upgrade/hr-a03?role=google", label: "Google signup", current: role === "google" },
            { href: "/mockups/hr-upgrade/hr-a03?role=existing", label: "Existing account", current: role === "existing" },
            { href: "/mockups/hr-upgrade/hr-a03?role=username", label: "Username step", current: role === "username" },
            { href: "/mockups/hr-upgrade/hr-a03?role=reprompt", label: "Older legal version", current: role === "reprompt" },
          ]}
        />
        <TermsGateMock key={role} role={role} />
      </main>
    </div>
  );
}
