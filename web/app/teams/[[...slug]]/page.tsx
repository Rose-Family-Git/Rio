import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { teamsEnabled } from "@/lib/flags";

export const metadata: Metadata = { title: "Teams · RIO" };

export default function Page() {
  if (!teamsEnabled()) notFound();
  // Pilot shell only. Coach layout and Team UI land in later COA PRs.
  return (
    <main>
      <h1>Teams</h1>
      <p>Coach mode is enabled for this build.</p>
    </main>
  );
}
