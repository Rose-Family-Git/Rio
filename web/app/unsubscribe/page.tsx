import type { Metadata } from "next";
import { Suspense } from "react";
import { UnsubscribeView } from "@/components/UnsubscribeView";

export const metadata: Metadata = { title: "Unsubscribe · RIO" };

export default function Page() {
  return (
    <Suspense fallback={<p className="rio-wait">Loading</p>}>
      <UnsubscribeView />
    </Suspense>
  );
}
