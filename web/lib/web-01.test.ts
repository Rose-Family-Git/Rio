import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

test("WEB-01 keeps the front door, splits tool, redirects, and empty reviews rules", () => {
  const splash = readFileSync(new URL("../components/Splash.tsx", import.meta.url), "utf8");
  const footer = readFileSync(new URL("../components/Footer.tsx", import.meta.url), "utf8");
  const about = readFileSync(new URL("../components/AboutView.tsx", import.meta.url), "utf8");
  const more = readFileSync(new URL("../components/MoreView.tsx", import.meta.url), "utf8");
  const nav = readFileSync(new URL("../components/Nav.tsx", import.meta.url), "utf8");
  const summary = readFileSync(new URL("../components/ReviewSummary.tsx", import.meta.url), "utf8");
  const config = readFileSync(new URL("../next.config.ts", import.meta.url), "utf8");
  const lookup = readFileSync(new URL("../app/tools/800/Tool800Lookup.tsx", import.meta.url), "utf8");
  const reviewsLink = readFileSync(new URL("../components/PublicReviewsLink.tsx", import.meta.url), "utf8");
  const home = readFileSync(new URL("../components/HomeSections.tsx", import.meta.url), "utf8");
  const preview = readFileSync(new URL("../components/Preview800.tsx", import.meta.url), "utf8");

  const body = splash.indexOf("rio-hero-body");
  const go = splash.indexOf("<SplashContinue");
  assert.ok(body >= 0 && go > body);
  assert.match(splash, /Free while in beta/);
  assert.match(home, /Built for the 800/);
  assert.match(home, /Sample week 1/);
  assert.match(preview, /Try an 800 preview/);
  assert.match(home, /Intervals\.icu/);
  assert.match(home, /href="\/tools\/800"/);
  assert.equal(splash.includes("<SupportLine />"), false);
  assert.match(footer, /href="\/tools\/800"/);
  assert.match(footer, /800m Splits/);
  assert.match(footer, /<SupportLine \/>/);
  assert.equal(about.includes("rio-about-band-links"), false);
  assert.equal(about.includes("rio-web01-about-tool"), false);
  assert.match(more, /href="\/tools\/800"/);
  assert.match(nav, /PublicReviewsLink/);
  assert.match(nav, /Review Rio/);
  assert.equal(reviewsLink.includes("reviews-public"), false);
  assert.equal(reviewsLink.includes("@/lib/api"), false);
  assert.match(reviewsLink, /PUBLIC_REVIEWS_NAV_MIN = 5/);
  assert.match(summary, /total === 0 \? null/);
  assert.match(lookup, /2:02.9/);
  for (const line of [
    'source: "/login", destination: "/sign-in", permanent: true',
    'source: "/signup", destination: "/create-account", permanent: true',
    'source: "/calculator", destination: "/tools/800", permanent: true',
    'source: "/800", destination: "/tools/800", permanent: true',
    'source: "/how-it-works", destination: "/about", permanent: true',
    'source: "/pricing", destination: "/about", permanent: true',
    'source: "/800m-splits", destination: "/tools/800", permanent: true',
  ]) {
    assert.equal(config.includes(line), true, line);
  }
  assert.match(config, /apiProxyRewrites\(process\.env\.RIO_API_ORIGIN\)/);
});
