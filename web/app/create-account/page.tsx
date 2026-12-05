import { CreateAccountScreen } from "@/components/AuthScreen";
import { JsonLd } from "@/components/JsonLd";
import { teamsEnabled } from "@/lib/flags";
import { publicJsonLd, publicMetadata } from "@/lib/public-meta";

export const metadata = publicMetadata("/create-account");

export default function Page() {
  return (
    <>
      <JsonLd data={publicJsonLd("/create-account")} />
      <CreateAccountScreen teams={teamsEnabled()} />
    </>
  );
}
