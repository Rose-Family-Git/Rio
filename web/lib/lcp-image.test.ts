import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { LCP_IMAGE } from "./lcp-image.ts";

test("the landing preloads the same webp the splash image uses", () => {
  const page = readFileSync(new URL("../app/page.tsx", import.meta.url), "utf8");
  const splash = readFileSync(new URL("../components/Splash.tsx", import.meta.url), "utf8");
  const photo = readFileSync(new URL("../components/TrackPhoto.tsx", import.meta.url), "utf8");
  const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
  const enhance = readFileSync(new URL("../app/enhance.css", import.meta.url), "utf8");
  assert.match(page, /preload\(LCP_IMAGE\.src/);
  assert.match(page, /imageSrcSet: LCP_IMAGE\.srcSet/);
  assert.match(page, /fetchPriority: "high"/);
  assert.match(splash, /TrackPhoto priority/);
  assert.match(splash, /rio-splash-photo/);
  assert.match(photo, /srcSet=\{LCP_IMAGE\.srcSet\}/);
  assert.match(photo, /fetchPriority=\{priority \? "high" : "low"\}/);
  assert.match(photo, /rio-splash-photo/);
  assert.equal(LCP_IMAGE.src.endsWith(".webp"), true);
  assert.equal(LCP_IMAGE.src.includes("hero-track-curve"), true);
  assert.equal(LCP_IMAGE.sizes, "100vw");
  const splashRule = css.slice(css.indexOf(".rio-splash {"), css.indexOf(".rio-splash-copy"));
  assert.equal(splashRule.includes("startup-track"), false);
  const landing = enhance.slice(enhance.indexOf("/* Landing."), enhance.indexOf(".rio-old-home"));
  assert.equal(landing.includes("startup-track"), false);
  assert.match(landing, /\.rio-splash-photo/);
});
