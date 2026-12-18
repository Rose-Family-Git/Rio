import type { Metadata } from "next";
import { WatchStep } from "@/components/WatchStep";

export const metadata: Metadata = {
  title: "Watch · RIO",
  robots: { index: false, follow: false },
};

export default function Page() {
  return <WatchStep />;
}
