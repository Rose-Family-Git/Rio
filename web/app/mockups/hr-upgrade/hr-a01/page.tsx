import type { Metadata } from "next";
import { MockBar, StateNav } from "../chrome";
import { checkState, type QueryValue } from "../data";
import { CreateAccountMock } from "./form";

export const metadata: Metadata = {
  title: "HR-A01 Create account · RIO",
  robots: { index: false, follow: false },
};

export const instant = false;

type Query = { state?: QueryValue };

export default async function Page({ searchParams }: { searchParams: Promise<Query> }) {
  const query = await searchParams;
  const state = checkState(query.state);
  return (
    <div className="rio-hrm">
      <MockBar screen="HR-A01" role="email" />
      <main className="rio-hrm-main">
        <h1>Create account</h1>
        <p className="rio-hrm-lede">The Terms checkbox starts unchecked. This mockup does not create an account.</p>
        <StateNav
          label="Checkbox state"
          items={[
            { href: "/mockups/hr-upgrade/hr-a01", label: "Unchecked", current: state === "unchecked" },
            { href: "/mockups/hr-upgrade/hr-a01?state=error", label: "Submit while unchecked", current: state === "error" },
            { href: "/mockups/hr-upgrade/hr-a01?state=checked", label: "Checked", current: state === "checked" },
          ]}
        />
        <CreateAccountMock key={state} initial={state} />
      </main>
    </div>
  );
}
