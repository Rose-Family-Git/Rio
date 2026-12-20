import type { Metadata } from "next";
import { MockBar } from "../chrome";
import { HeartRateMock } from "../heart-panel";

export const metadata: Metadata = {
  title: "HR-A06 No-monitor runner · RIO",
  robots: { index: false, follow: false },
};

export default function Page() {
  return (
    <div className="rio-hrm">
      <MockBar screen="HR-A06" role="no-monitor" />
      <main className="rio-hrm-main">
        <h1>Heart rate</h1>
        <p className="rio-hrm-lede">
          A no-monitor runner does not see the detailed heart-rate toggle. The rest of the page stays usable.
        </p>
        <HeartRateMock noMonitor showOptIn={false} />
      </main>
    </div>
  );
}
