import { Suspense } from "react";
import { JsonLd } from "@/components/JsonLd";
import { UnsubscribeView } from "@/components/UnsubscribeView";
import { publicJsonLd, publicMetadata } from "@/lib/public-meta";

export const metadata = publicMetadata("/unsubscribe");

export default function Page() {
  return (
    <>
      <JsonLd data={publicJsonLd("/unsubscribe")} />
      <Suspense fallback={<p className="rio-wait">Loading</p>}>
        <UnsubscribeView />
      </Suspense>
    </>
  );
}
