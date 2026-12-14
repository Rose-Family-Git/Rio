import type { Metadata } from "next";
import { connection } from "next/server";
import { MoreView } from "@/components/MoreView";
import { reviewsEnabled } from "@/lib/flags";

export const metadata: Metadata = { title: "More · RIO" };

// The reviews flag is request data. Block so a closed flag hides the link.
export const instant = false;

export default async function Page() {
  await connection();
  return <MoreView reviewsOn={reviewsEnabled()} />;
}
