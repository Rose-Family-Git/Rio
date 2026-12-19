import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { CoachSignUpView } from "@/components/CoachSignUpView";
import { teamsEnabled } from "@/lib/flags";

export const metadata: Metadata = {
  title: "Coach sign-up · RIO",
  robots: { index: false, follow: false },
};

export const instant = false;

export default function Page() {
  if (!teamsEnabled()) notFound();
  return <CoachSignUpView />;
}
