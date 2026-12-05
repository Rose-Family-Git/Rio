import type { Metadata } from "next";
import { ReviewForm } from "@/components/ReviewForm";
import "./review.css";

export const metadata: Metadata = {
  title: "Review Rio · RIO",
  robots: { index: false, follow: false },
};

export default function Page() {
  return <ReviewForm />;
}
