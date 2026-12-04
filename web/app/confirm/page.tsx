import { ConfirmScreen } from "@/components/AuthScreen";
import { JsonLd } from "@/components/JsonLd";
import { publicJsonLd, publicMetadata } from "@/lib/public-meta";

export const metadata = publicMetadata("/confirm");

export default function Page() {
  return (
    <>
      <JsonLd data={publicJsonLd("/confirm")} />
      <ConfirmScreen />
    </>
  );
}
