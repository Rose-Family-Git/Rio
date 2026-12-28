import Link from "next/link";
import { TrackPhoto } from "./TrackPhoto";
import { Footer } from "./Footer";
import { HomeSections } from "./HomeSections";
import { HomepageMotion } from "./HomepageMotion";
import { PublicTopBar } from "./PublicTopBar";
import { ScrollCue } from "./ScrollCue";
import { SplashContinue } from "./SplashContinue";
import "./homepage-hero.css";
import "./homepage-landing.css";

/** Landing copy. Rendered on the server so the headline is in the HTML. */
export function Splash() {
  return (
    <HomepageMotion>
      <div className="rio-home-track">
        <div className="rio-home-photo" aria-hidden="true">
          <TrackPhoto priority className="rio-splash-photo" />
        </div>
        <div className="rio-home-scrim" aria-hidden="true" />
        <div className="rio-hero rio-web01-hero">
          <div className="rio-hero-photo-scrim" aria-hidden="true" />
          <PublicTopBar variant="hero" loginHref="/sign-in?skip=1" />
          <main className="rio-splash-copy">
            <div className="rio-hero-leftcol">
              <h1>
                <span className="rio-hero-left">
                  <span>Your race,</span>
                  <span>your plan</span>
                </span>
                <span className="rio-hero-right">
                  <span>Your</span>
                  <span>result</span>
                </span>
              </h1>
              <div className="rio-hero-built">
                <p className="rio-hero-built-kicker">
                  Built for
                  <br />
                  the 800m
                </p>
                <span className="rio-hero-rule" aria-hidden="true" />
                <p className="rio-hero-body rio-splash-support">
                  Every rep, phase, and recovery day dialed to your own times—so you focus on running fast.
                </p>
              </div>
            </div>
            <p className="rio-hero-mark">
              <Link href="/" aria-label="RIO">
                RIO
              </Link>
            </p>
            <div className="rio-hero-cta">
              <SplashContinue />
            </div>
            <ScrollCue />
          </main>
        </div>
        <HomeSections />
        <div className="rio-home-foot rio-home-band">
          <div className="rio-home-band-lit" aria-hidden="true" />
          <div className="rio-home-band-inner">
            <div className="rio-home-band-cta">
              <Link className="rio-hero-go rio-home-get" href="/create-account">
                <span className="rio-hero-go-pill">Get started</span>
                <span className="rio-hero-go-arrow" aria-hidden="true">
                  →
                </span>
              </Link>
              <p>Free while in beta.</p>
              <Link className="rio-home-coach" href="/for-coaches">
                Coaching a team?
              </Link>
            </div>
            <Footer showAbout showMedical={false} showSupport={false} />
          </div>
        </div>
      </div>
    </HomepageMotion>
  );
}
