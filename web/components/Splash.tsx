import Link from "next/link";
import { LCP_IMAGE } from "@/lib/lcp-image";
import { SPLASH_LINE } from "@/lib/product-message";
import { Footer, PhotoCredit } from "./Footer";
import { HomeSections } from "./HomeSections";
import { SignedOutNav } from "./SignedOutNav";
import { SplashContinue } from "./SplashContinue";
import "./web-01.css";

const GIANT = "https://www.pexels.com/@giantasparagus/";

/** Landing copy. Rendered on the server so the headline is in the HTML. */
export function Splash() {
  return (
    <>
      <div className="rio-web01-hero">
        <picture className="rio-splash-picture">
          <source srcSet={LCP_IMAGE.srcSet} sizes={LCP_IMAGE.sizes} type={LCP_IMAGE.type} />
          <source srcSet={LCP_IMAGE.jpgSrcSet} sizes={LCP_IMAGE.sizes} />
          <img
            className="rio-splash-photo"
            src={LCP_IMAGE.src}
            width={LCP_IMAGE.width}
            height={LCP_IMAGE.height}
            alt=""
            fetchPriority="high"
          />
        </picture>
        <div className="rio-splash-shade" aria-hidden="true" />
        <SignedOutNav tone="photo" loginHref="/sign-in?skip=1" showReviews />
        <main className="rio-splash-copy">
          <p className="rio-brand-owned">Runner Intelligence Owned</p>
          <h1>
            Your Race,
            <br />
            Your Plan,
            <br />
            Your Result
          </h1>
          <p className="rio-splash-support">{SPLASH_LINE}</p>
          <div className="rio-web01-cta">
            <div className="rio-web01-cta-row">
              <SplashContinue />
              <Link className="rio-web01-coach-link" href="/for-coaches">
                Coaching a team?
              </Link>
            </div>
            <p className="rio-web01-free">Free while in beta.</p>
          </div>
        </main>
        <div className="rio-splash-strip">
          <PhotoCredit onPhoto href={GIANT}>
            Photo by Giant Asparagus on Pexels
          </PhotoCredit>
        </div>
      </div>
      <HomeSections />
      <div className="rio-home-foot">
        <Footer showAbout showMedical={false} showSupport={false} />
      </div>
    </>
  );
}
