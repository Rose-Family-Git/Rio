import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { ReviewForm } from "@/components/ReviewForm";
import { reviewsEnabled } from "@/lib/flags";
import "./review.css";

export const metadata: Metadata = {
  title: "Review Rio · RIO",
  robots: { index: false, follow: false },
};

// The source is request data. Block so the standing link is in the first HTML.
export const instant = false;

type ReviewQuery = { source?: string | string[] };

export default async function Page({ searchParams }: { searchParams: Promise<ReviewQuery> }) {
  await connection();
  if (!reviewsEnabled()) notFound();
  const query = await searchParams;
  const raw = Array.isArray(query.source) ? query.source[0] : query.source;
  return <ReviewForm source={typeof raw === "string" ? raw : ""} />;
}
