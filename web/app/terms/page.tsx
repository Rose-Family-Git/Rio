import { JsonLd } from "@/components/JsonLd";
import { LegalDocument } from "@/components/LegalDocument";
import { TERMS } from "@/lib/legal-copy";
import { publicJsonLd, publicMetadata } from "@/lib/public-meta";

export const metadata = publicMetadata("/terms");

export default function Page() {
  return (
    <>
      <JsonLd data={publicJsonLd("/terms")} />
      <LegalDocument page={TERMS} />
    </>
  );
}
