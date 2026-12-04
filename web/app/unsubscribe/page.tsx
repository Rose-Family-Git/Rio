import type { Metadata } from "next";
import { UnsubscribeView } from "@/components/UnsubscribeView";

export const metadata: Metadata = { title: "Unsubscribe · RIO" };

export default async function Page({
  searchParams,
}: {
  searchParams: Promise<{ u?: string; s?: string }>;
}) {
  const params = await searchParams;
  return <UnsubscribeView userId={params.u || ""} signature={params.s || ""} />;
}
