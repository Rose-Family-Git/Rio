import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { TeamView } from "@/components/TeamView";
import { teamsEnabled } from "@/lib/flags";

export const metadata: Metadata = {
  title: "Team · RIO",
  robots: { index: false, follow: false },
};

// Flag-off calls notFound(), which drops this segment on purpose.
export const instant = false;

export default function Page() {
  if (!teamsEnabled()) notFound();
  return <TeamView />;
}
