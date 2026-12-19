import type { Metadata } from "next";
import Link from "next/link";
import { MockBar } from "./chrome";

export const metadata: Metadata = {
  title: "Coach sign-up mockups · RIO",
  robots: { index: false, follow: false },
};

const SCREENS = [
  { href: "/mockups/coach-signup/cs-01", label: "CS-01 Coach sign-up" },
  { href: "/mockups/coach-signup/cs-02", label: "CS-02 Pending approval" },
  { href: "/mockups/coach-signup/cs-03", label: "CS-03 Coach requests" },
  { href: "/mockups/coach-signup/cs-03?view=empty", label: "CS-03 Empty queue" },
  { href: "/mockups/coach-signup/cs-03?view=reviewed", label: "CS-03 Approved and declined" },
] as const;

export default function Page() {
  return (
    <div className="rio-cs">
      <MockBar screen="Index" role="index" />
      <main className="rio-cs-main">
        <h1>Coach sign-up mockups</h1>
        <p className="rio-cs-lede">
          Rough screens for review. The names and emails are fake. Nothing is saved and no email is sent.
        </p>
        <nav className="rio-cs-screens" aria-label="Screens">
          {SCREENS.map((screen) => (
            <Link key={screen.href} href={screen.href}>
              {screen.label}
            </Link>
          ))}
        </nav>
      </main>
    </div>
  );
}
