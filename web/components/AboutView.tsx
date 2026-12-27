"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Footer, PhotoCredit } from "./Footer";
import { Nav } from "./Nav";
import { PublicTopBar } from "./PublicTopBar";
import { TrackPhoto } from "./TrackPhoto";
import { ABOUT } from "@/lib/about";
import { aboutAppNav, aboutSignupPrompts } from "@/lib/about-nav";
import { useAuth } from "@/lib/auth";
import { STAGGER_HOLD_MS } from "@/lib/motion";
import { VIS15, aboutAccountClass } from "@/lib/vis-15";
import "./vis-15.css";
import "./web-01.css";
import "./public-track.css";
import "./homepage-hero.css";
import "./about-public.css";

export function AboutView({ signedIn = false }: { signedIn?: boolean }) {
  return <AboutBody signedIn={signedIn} />;
}

function AboutBody({ signedIn }: { signedIn: boolean }) {
  const { status, athlete } = useAuth();
  const [arm, setArm] = useState(false);
  const [rise, setRise] = useState(false);
  const compact = athlete?.prefs.compact === true;
  const prompts = aboutSignupPrompts(signedIn, status, athlete != null);
  const appNav = aboutAppNav(signedIn, status);

  useEffect(() => {
    const key = "rio-motion-page";
    const first = window.sessionStorage.getItem(key) !== "about";
    window.sessionStorage.setItem(key, "about");
    if (first) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setArm(true);
    }
  }, []);

  useEffect(() => {
    if (!arm) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setRise(true);
    const timer = window.setTimeout(() => setRise(false), STAGGER_HOLD_MS);
    return () => window.clearTimeout(timer);
  }, [arm]);

  return (
    <div className={compact ? `page-about rio-public-page ${VIS15} is-compact` : `page-about rio-public-page ${VIS15}`}>
      <div className="rio-home-photo" aria-hidden="true">
        <TrackPhoto />
      </div>
      <div className="rio-home-scrim" aria-hidden="true" />
      {appNav ? <Nav signedIn={signedIn} /> : <PublicTopBar variant="public" loginHref="/sign-in" />}
      <main className={rise ? "rio-stagger" : undefined}>
        <header className="rio-about-banner">
          <div className="rio-about-shade" aria-hidden="true" />
          <div className="rio-about-title">
            <p className="rio-index rio-index-light">ABOUT</p>
            <h1>{ABOUT.heading}</h1>
          </div>
        </header>
        {ABOUT.sections.map((section) => (
          <section key={section.title} className="rio-card rio-glass">
            <p className="rio-mark-label">{section.title}</p>
            {section.visible.map((paragraph, index) =>
              index === 0 ? (
                <p key={paragraph} className="rio-note">
                  {paragraph}
                </p>
              ) : (
                <p key={paragraph} className="rio-prose">
                  {paragraph}
                </p>
              ),
            )}
            {section.rows.length > 0 ? (
              <div className="rio-fields">
                {section.rows.map((row) => (
                  <div key={row.label} className="rio-field">
                    <div className="rio-k">{row.label}</div>
                    <div className="rio-v">{row.line}</div>
                  </div>
                ))}
              </div>
            ) : null}
            {section.closing.map((paragraph) => (
              <p key={paragraph} className="rio-prose">
                {paragraph}
              </p>
            ))}
            {section.hidden.length > 0 ? (
              <div hidden>
                {section.hidden.map((paragraph) => (
                  <p key={paragraph} className="rio-prose">
                    {paragraph}
                  </p>
                ))}
              </div>
            ) : null}
          </section>
        ))}
        <div className="rio-about-band">
          <p className="rio-web01-about-tool">
            <Link href="/tools/800">800m Splits</Link>
          </p>
          {prompts ? (
            <div className="rio-quick">
              <Link className={aboutAccountClass(prompts, "create")} href="/create-account">
                Create account
              </Link>
              <Link className={aboutAccountClass(prompts, "sign-in")} href="/sign-in">
                Sign in
              </Link>
            </div>
          ) : null}
          <PhotoCredit>{ABOUT.credit}</PhotoCredit>
          <p className="rio-about-band-links">
            <Link href="/tools/800">800m Splits</Link>
            {" · "}
            <Link href="/privacy">Privacy</Link>
            {" · "}
            <Link href="/terms">Terms</Link>
          </p>
        </div>
        <Footer page="about" />
      </main>
    </div>
  );
}
