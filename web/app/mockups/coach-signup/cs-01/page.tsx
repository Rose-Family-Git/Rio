import type { Metadata } from "next";
import { MockBar } from "../chrome";
import { SignUpForm } from "./form";

export const metadata: Metadata = {
  title: "CS-01 Coach sign-up · RIO",
  robots: { index: false, follow: false },
};

export default function Page() {
  return (
    <div className="rio-cs">
      <MockBar screen="CS-01" role="applicant" />
      <main className="rio-cs-main">
        <h1>Coach sign-up</h1>
        <p className="rio-cs-lede">
          Apply to coach. This account stays an athlete account until an admin approves the request.
        </p>
        <SignUpForm />
      </main>
    </div>
  );
}
