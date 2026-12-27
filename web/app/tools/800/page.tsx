import { Footer } from "@/components/Footer";
import { JsonLd } from "@/components/JsonLd";
import { PublicTopBar } from "@/components/PublicTopBar";
import { TrackPhoto } from "@/components/TrackPhoto";
import { publicJsonLd, publicMetadata } from "@/lib/public-meta";
import { Tool800Lookup } from "./Tool800Lookup";
import "./tools.css";
import "@/components/public-track.css";
import "@/components/homepage-hero.css";

export const metadata = publicMetadata("/tools/800");

export default function Page() {
  return (
    <div className="page-tool-800 rio-public-page">
      <JsonLd data={publicJsonLd("/tools/800")} />
      <div className="rio-home-photo" aria-hidden="true">
        <TrackPhoto />
      </div>
      <div className="rio-home-scrim" aria-hidden="true" />
      <PublicTopBar variant="public" loginHref="/sign-in" />
      <main>
        <Tool800Lookup />
        <noscript>
          <p>Turn on JavaScript to see splits.</p>
        </noscript>
        <Footer />
      </main>
    </div>
  );
}
