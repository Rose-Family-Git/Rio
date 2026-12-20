import Link from "next/link";
import { LCP_IMAGE } from "@/lib/lcp-image";
import { SPLASH_LINE } from "@/lib/product-message";
import { Footer, PhotoCredit } from "./Footer";
import { PublicReviewsLink } from "./PublicReviewsLink";
import { SplashContinue } from "./SplashContinue";
import "./web-01.css";

const GIANT = "https://www.pexels.com/@giantasparagus/";

const SAMPLE_WEEK = [
  "Monday: easy run",
  "Tuesday: short reps",
  "Wednesday: rest",
  "Thursday: longer reps",
  "Friday: easy run",
  "Saturday: longer easy run",
  "Sunday: rest",
] as const;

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
        <header className="rio-nav rio-nav-signed-out rio-splash-bar">
          <div className="rio-nav-row">
            <Link className="rio-brand" href="/">
              RIO
            </Link>
            <div className="rio-splash-actions">
              <PublicReviewsLink />
              <Link className="rio-signed-out-login" href="/sign-in?skip=1">
                Log in
              </Link>
            </div>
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
          <div className="rio-web01-cta">
            <SplashContinue />
            <p className="rio-web01-free">Rio is free.</p>
          </div>
        </main>
        <div className="rio-splash-strip">
          <PhotoCredit onPhoto href={GIANT}>
            Photo by Giant Asparagus on Pexels
          </PhotoCredit>
          <Footer onPhoto showAbout showMedical={false} />
        </div>
      </div>
      <section className="rio-web01-band" aria-label="How Rio works">
        <h2>How it works</h2>
        <ol>
          <li>Enter the 800 you can run now, the start day, the goal time, and the race day.</li>
          <li>Follow the sessions on the week Rio writes.</li>
          <li>Log the runs you finish. The weeks after a logged run can change.</li>
        </ol>
        <h3>A sample week</h3>
        <ul>
          {SAMPLE_WEEK.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
        <h3>Watches</h3>
        <p>Watches that send runs to Intervals.icu can bring those runs into Rio.</p>
        <p>
          <Link href="/tools/800">800m Splits</Link>
        </p>
      </section>
    </>
  );
}
