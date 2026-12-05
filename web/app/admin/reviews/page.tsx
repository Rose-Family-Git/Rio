import type { Metadata } from "next";
import { AdminReviewsView } from "@/components/AdminReviewsView";

export const metadata: Metadata = { title: "Review queue · RIO" };

export default function Page() {
  return <AdminReviewsView />;
}
