import type { Metadata } from "next";
import Link from "next/link";
import { MockBar } from "./chrome";
import { INDEX_LINKS } from "./data";

export const metadata: Metadata = {
  title: "HR upgrade mockups · RIO",
  robots: { index: false, follow: false },
};

export default function Page() {
  return (
    <div className="rio-hrm">
      <MockBar screen="Index" role="index" />
      <main className="rio-hrm-main">
        <h1>HR upgrade mockups</h1>
        <p className="rio-hrm-lede">
          Rough screens for review. The names, emails, and heart-rate numbers are fake. Nothing is saved and no account is created.
        </p>
        <nav className="rio-hrm-screens" aria-label="Screens">
          {INDEX_LINKS.map((screen) => (
            <Link key={screen.href} href={screen.href}>
              {screen.label}
            </Link>
          ))}
        </nav>
      </main>
    </div>
  );
}
