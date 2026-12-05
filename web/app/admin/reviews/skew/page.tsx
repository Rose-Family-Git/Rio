import type { Metadata } from "next";
import { AdminSkewView } from "@/components/AdminSkewView";

export const metadata: Metadata = { title: "Review sources · RIO" };

export default function Page() {
  return <AdminSkewView />;
}
