import ResetPasswordPage from "@/components/ResetPasswordPage";
import { JsonLd } from "@/components/JsonLd";
import { publicJsonLd, publicMetadata } from "@/lib/public-meta";

export const metadata = publicMetadata("/update-password");

export default function Page() {
  return (
    <>
      <JsonLd data={publicJsonLd("/update-password")} />
      <ResetPasswordPage />
    </>
  );
}
