"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { shareHero } from "./present/motion";
import { useEffect, useState } from "react";
import { Footer } from "./Footer";
import { Nav } from "./Nav";
import { RequireUser } from "./RequireUser";
import { stopPreview } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { forgetLanding } from "@/lib/landing";
import { STAGGER_HOLD_MS } from "@/lib/motion";
import { MORE_LINKS } from "@/lib/profile";
import { teamsEnabled } from "@/lib/flags";
import { useReviewsEnabled } from "@/lib/reviews-flag";
import { VIS15 } from "@/lib/vis-15";
import "./vis-15.css";
import "./web-01.css";

export function MoreView({ reviewsOn = true }: { reviewsOn?: boolean }) {
  return (
    <RequireUser title="More" pageClass="page-more">
      <MoreBody reviewsOn={reviewsOn} />
    </RequireUser>
  );
}

function MoreBody({ reviewsOn }: { reviewsOn: boolean }) {
  const router = useRouter();
  const { athlete, signOut } = useAuth();
  const layoutReviews = useReviewsEnabled();
  const showReviews = reviewsOn && layoutReviews;
  const listed = showReviews ? MORE_LINKS : MORE_LINKS.filter((item) => !item.href.startsWith("/review"));
  const coach = teamsEnabled() && athlete?.role === "coach";
  const links = coach
    ? [{ href: "/team", label: "Team", blurb: "Your athletes, sessions, and team notes." }, ...listed]
    : teamsEnabled() && athlete?.role !== "coach"
      ? [
          ...listed.slice(0, 3),
          { href: "/coach-signup", label: "Coach sign-up", blurb: "Apply to coach. An admin reviews the request." },
          ...listed.slice(3),
        ]
      : listed;
  const [arm, setArm] = useState(false);
  const [rise, setRise] = useState(false);
  const compact = athlete?.prefs.compact === true;

  useEffect(() => {
    const key = "rio-motion-page";
    const first = window.sessionStorage.getItem(key) !== "more";
    window.sessionStorage.setItem(key, "more");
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
    <div className={compact ? `page-more rio-v3 ${VIS15} is-compact` : `page-more rio-v3 ${VIS15}`}>
      <Nav />
      <main className={rise ? "rio-stagger" : undefined}>
        <header className="rio-hero">
          <h1>More</h1>
          <p className="rio-range">Past seasons, settings, and help.</p>
        </header>
        <div className="rio-more-list">
          {links.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="rio-card rio-card-tight rio-more-row"
              onPointerDown={item.href === "/creators" || item.href === "/about" ? undefined : shareHero}
            >
              <span className="rio-more-copy">
                <span className="rio-mark-label">{item.label}</span>
                <span className="rio-note">{item.blurb}</span>
              </span>
              <span className="rio-more-chevron" aria-hidden="true">
                ›
              </span>
            </Link>
          ))}
        </div>
        <p className="rio-web01-more-tool">
          <Link href="/tools/800">800m Splits</Link>
        </p>
        <p className="rio-more-logout">
          <button
            type="button"
            className="rio-logout"
            onClick={() => {
              stopPreview();
              forgetLanding();
              void signOut().then(() => {
                router.replace("/sign-in");
                router.refresh();
              });
            }}
          >
            Log out
          </button>
        </p>
        <Footer page="more" />
      </main>
    </div>
  );
}
