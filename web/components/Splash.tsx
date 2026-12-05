import Link from "next/link";
import { LCP_IMAGE } from "@/lib/lcp-image";
import { SPLASH_LINE } from "@/lib/product-message";
import { Footer, PhotoCredit } from "./Footer";
import { SplashContinue } from "./SplashContinue";
import { SupportLine } from "./SupportLine";

const GIANT = "https://www.pexels.com/@giantasparagus/";

/** Landing copy. Rendered on the server so the headline is in the HTML. */
export function Splash() {
  return (
    <>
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
      <main className="rio-splash-copy">
        <p className="rio-brand-mark">RIO</p>
        <p className="rio-brand-owned">Runner Intelligence Owned</p>
        <h1>
          Your Race,
          <br />
          Your Plan,
          <br />
          Your Result
        </h1>
        <p className="rio-reason-line">Every rep has a reason</p>
        <p>{SPLASH_LINE}</p>
        <SupportLine />
        <div className="rio-splash-actions">
          <SplashContinue />
          <Link className="rio-splash-login" href="/sign-in?skip=1">
            Log in
          </Link>
        </div>
      </main>
      <div className="rio-splash-strip">
        <PhotoCredit onPhoto href={GIANT}>
          Photo by Giant Asparagus on Pexels
        </PhotoCredit>
        <Footer onPhoto showAbout showMedical={false} />
      </div>
    </>
  );
}
