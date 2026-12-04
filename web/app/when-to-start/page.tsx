import type { Metadata } from "next";
import { WhenToStart } from "@/components/WhenToStart";

export const metadata: Metadata = { title: "When to start your 800 season · RIO" };

export default function Page() {
  return <WhenToStart />;
}
