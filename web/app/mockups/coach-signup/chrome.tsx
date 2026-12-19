import Link from "next/link";
import type { QueueView } from "./data";

type Role = "applicant" | "admin" | "index";

export function MockBar({ screen, role }: { screen: string; role: Role }) {
  return (
    <header className="rio-cs-bar">
      <Link className="rio-cs-back" href="/mockups/coach-signup">
        Mockup index
      </Link>
      <p className="rio-cs-id">{screen}</p>
      <nav className="rio-cs-role" aria-label="Role">
        <Link href="/mockups/coach-signup/cs-01" aria-current={role === "applicant" ? "page" : undefined}>
          Applicant
        </Link>
        <Link href="/mockups/coach-signup/cs-03" aria-current={role === "admin" ? "page" : undefined}>
          Admin
        </Link>
      </nav>
    </header>
  );
}

export function QueueNav({ view }: { view: QueueView }) {
  return (
    <nav className="rio-cs-states" aria-label="Queue state">
      <Link href="/mockups/coach-signup/cs-03" aria-current={view === "pending" ? "page" : undefined}>
        Pending
      </Link>
      <Link href="/mockups/coach-signup/cs-03?view=empty" aria-current={view === "empty" ? "page" : undefined}>
        Empty
      </Link>
      <Link href="/mockups/coach-signup/cs-03?view=reviewed" aria-current={view === "reviewed" ? "page" : undefined}>
        Approved and declined
      </Link>
    </nav>
  );
}
