import type { Metadata } from "next";
import { SessionView } from "@/components/SessionView";
import { sessionDateHeading } from "@/lib/session";

export const metadata: Metadata = { title: "Session · RIO" };

// The date is request data. Block so the heading is in the first HTML, not a later stream.
export const instant = false;

type SessionQuery = { date?: string | string[] };

export default async function Page({ searchParams }: { searchParams: Promise<SessionQuery> }) {
  const query = await searchParams;
  const raw = Array.isArray(query.date) ? query.date[0] : query.date;
  const heading = sessionDateHeading(typeof raw === "string" ? raw : "");
  return <SessionView initialDate={heading.range} />;
}
