import { Suspense } from "react";
import { preload } from "react-dom";
import { Gate } from "@/components/Gate";
import { JsonLd } from "@/components/JsonLd";
import { ReviewsLanding } from "@/components/ReviewsLanding";
import { Splash } from "@/components/Splash";
import { LCP_IMAGE } from "@/lib/lcp-image";
import { publicJsonLd, publicMetadata } from "@/lib/public-meta";

export const metadata = publicMetadata("/");

export default function Page() {
  preload(LCP_IMAGE.src, {
    as: "image",
    fetchPriority: "high",
    imageSrcSet: LCP_IMAGE.srcSet,
    imageSizes: LCP_IMAGE.sizes,
    type: LCP_IMAGE.type,
  });
  return (
    <>
      <JsonLd data={publicJsonLd("/")} />
      <Gate>
        <Splash />
      </Gate>
      <Suspense fallback={null}>
        <ReviewsLanding />
      </Suspense>
    </>
  );
}
