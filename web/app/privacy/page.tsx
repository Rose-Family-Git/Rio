import { JsonLd } from "@/components/JsonLd";
import { LegalDocument } from "@/components/LegalDocument";
import { PRIVACY } from "@/lib/legal-copy";
import { publicJsonLd, publicMetadata } from "@/lib/public-meta";

export const metadata = publicMetadata("/privacy");

export default function Page() {
  return (
    <>
      <JsonLd data={publicJsonLd("/privacy")} />
      <LegalDocument page={PRIVACY} />
    </>
  );
}
