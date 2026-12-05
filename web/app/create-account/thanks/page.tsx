import { ThanksScreen } from "@/components/AuthScreen";
import { JsonLd } from "@/components/JsonLd";
import { teamsEnabled } from "@/lib/flags";
import { publicJsonLd, publicMetadata } from "@/lib/public-meta";

export const metadata = publicMetadata("/create-account/thanks");

export default function Page() {
  return (
    <>
      <JsonLd data={publicJsonLd("/create-account/thanks")} />
      <ThanksScreen teams={teamsEnabled()} />
    </>
  );
}
