import { Gate } from "@/components/Gate";
import { JsonLd } from "@/components/JsonLd";
import { Splash } from "@/components/Splash";
import { publicJsonLd, publicMetadata } from "@/lib/public-meta";

export const metadata = publicMetadata("/");

export default function Page() {
  return (
    <>
      <JsonLd data={publicJsonLd("/")} />
      <Gate>
        <Splash />
      </Gate>
    </>
  );
}
