import { AboutView } from "@/components/AboutView";
import { JsonLd } from "@/components/JsonLd";
import { publicJsonLd, publicMetadata } from "@/lib/public-meta";

export const metadata = publicMetadata("/about");

export default function Page() {
  return (
    <>
      <JsonLd data={publicJsonLd("/about")} />
      <AboutView />
    </>
  );
}
