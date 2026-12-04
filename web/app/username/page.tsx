import type { Metadata } from "next";
import { UsernameFinish } from "@/components/UsernameFinish";

export const metadata: Metadata = {
  title: "Username · RIO",
  robots: { index: false, follow: false },
};

export default function Page() {
  return <UsernameFinish />;
}
