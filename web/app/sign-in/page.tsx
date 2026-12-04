import { SignInScreen } from "@/components/AuthScreen";
import { JsonLd } from "@/components/JsonLd";
import { publicJsonLd, publicMetadata } from "@/lib/public-meta";

export const metadata = publicMetadata("/sign-in");

export default function Page() {
  return (
    <>
      <JsonLd data={publicJsonLd("/sign-in")} />
      <SignInScreen />
    </>
  );
}
