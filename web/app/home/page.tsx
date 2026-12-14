import type { Metadata } from "next";
import { connection } from "next/server";
import { HomeView } from "@/components/HomeView";
import { reviewsEnabled } from "@/lib/flags";

export const metadata: Metadata = { title: "Home · RIO" };

// The reviews flag is request data. Block so a closed flag hides the card.
export const instant = false;

export default async function Page() {
  await connection();
  return <HomeView reviewsOn={reviewsEnabled()} />;
}
