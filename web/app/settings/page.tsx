import type { Metadata } from "next";
import { Suspense } from "react";
import { SettingsView } from "@/components/SettingsView";
import { teamsEnabled } from "@/lib/flags";

export const metadata: Metadata = { title: "Settings · RIO" };

export default function Page() {
  return (
    <Suspense fallback={<p className="rio-wait">Loading</p>}>
      <SettingsView teams={teamsEnabled()} />
    </Suspense>
  );
}
