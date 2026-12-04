import { ForgotScreen } from "@/components/AuthScreen";
import { JsonLd } from "@/components/JsonLd";
import { publicJsonLd, publicMetadata } from "@/lib/public-meta";

export const metadata = publicMetadata("/forgot-password");

export default function Page() {
  return (
    <>
      <JsonLd data={publicJsonLd("/forgot-password")} />
      <ForgotScreen />
    </>
  );
}
