import Link from "next/link";
import { SPLASH_LINE } from "@/lib/product-message";
import { Footer, PhotoCredit } from "./Footer";
import { SplashContinue } from "./SplashContinue";

const GIANT = "https://www.pexels.com/@giantasparagus/";

/** Landing copy. Rendered on the server so the headline is in the HTML. */
export function Splash() {
  return (
    <>
      <header className="rio-nav rio-nav-signed-out rio-splash-bar">
        <div className="rio-nav-row">
          <Link className="rio-brand" href="/">
            RIO
          </Link>
          <Link className="rio-signed-out-login" href="/sign-in?skip=1">
            Log in
          </Link>
        </div>
      </header>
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
        <div className="rio-splash-actions">
          <SplashContinue />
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
