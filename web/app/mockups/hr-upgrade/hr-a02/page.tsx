import type { Metadata } from "next";
import { MockBar, StateNav } from "../chrome";
import { checkState, type QueryValue } from "../data";
import { CoachSignUpMock } from "./form";

export const metadata: Metadata = {
  title: "HR-A02 Coach sign-up · RIO",
  robots: { index: false, follow: false },
};

export const instant = false;

type Query = { state?: QueryValue };

export default async function Page({ searchParams }: { searchParams: Promise<Query> }) {
  const query = await searchParams;
  const state = checkState(query.state);
  return (
    <div className="rio-hrm">
      <MockBar screen="HR-A02" role="email" />
      <main className="rio-hrm-main">
        <h1>Coach sign-up</h1>
        <p className="rio-hrm-lede">
          Apply to coach. The Terms checkbox starts unchecked. This account stays an athlete account until an admin approves the request.
        </p>
        <StateNav
          label="Checkbox state"
          items={[
            { href: "/mockups/hr-upgrade/hr-a02", label: "Unchecked", current: state === "unchecked" },
            { href: "/mockups/hr-upgrade/hr-a02?state=error", label: "Submit while unchecked", current: state === "error" },
            { href: "/mockups/hr-upgrade/hr-a02?state=checked", label: "Checked", current: state === "checked" },
          ]}
        />
        <CoachSignUpMock key={state} initial={state} />
      </main>
    </div>
  );
}
