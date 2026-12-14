import type { Metadata } from "next";
import { IntervalsCallback } from "@/components/IntervalsCallback";

export const metadata: Metadata = {
  robots: { index: false, follow: false },
};

export default function Page() {
  return <IntervalsCallback />;
}
