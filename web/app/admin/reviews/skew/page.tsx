import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { AdminSkewView } from "@/components/AdminSkewView";
import { reviewsEnabled } from "@/lib/flags";

export const metadata: Metadata = { title: "Review sources · RIO" };

// The reviews flag is request data. Block so a closed flag is a missing page.
export const instant = false;

export default async function Page() {
  await connection();
  if (!reviewsEnabled()) notFound();
  return <AdminSkewView />;
}
