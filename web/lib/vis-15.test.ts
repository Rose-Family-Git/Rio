import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  ABOUT_CROP,
  CREATORS_CROP,
  aboutAccountClass,
  adminActionClass,
  profileSaveClass,
  reviewPublishClass,
  settingsSubmitClass,
} from "./vis-15.ts";

const css = readFileSync(new URL("../components/vis-15.css", import.meta.url), "utf8");
const globals = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
const about = readFileSync(new URL("../components/AboutView.tsx", import.meta.url), "utf8");
const creators = readFileSync(new URL("../components/CreatorsView.tsx", import.meta.url), "utf8");
const settings = readFileSync(new URL("../components/SettingsView.tsx", import.meta.url), "utf8");
const profile = readFileSync(new URL("../components/ProfileView.tsx", import.meta.url), "utf8");
const admin = readFileSync(new URL("../components/AdminView.tsx", import.meta.url), "utf8");
const reviews = readFileSync(new URL("../components/AdminReviewsView.tsx", import.meta.url), "utf8");
const missing = readFileSync(new URL("../app/not-found.tsx", import.meta.url), "utf8");
const creatorsCopy = readFileSync(new URL("./creators-copy.ts", import.meta.url), "utf8");

const pages = [
  "../components/AboutView.tsx",
  "../components/CreatorsView.tsx",
  "../components/MoreView.tsx",
  "../components/GuideView.tsx",
  "../components/ProfileView.tsx",
  "../components/SettingsView.tsx",
  "../components/PastSeasonsView.tsx",
  "../components/AdminView.tsx",
  "../components/AdminReviewsView.tsx",
  "../components/AdminSkewView.tsx",
  "../app/not-found.tsx",
];

test("these pages use the four type sizes, a 16px rhythm, and 44px targets", () => {
  for (const token of ["var(--fs-16)", "var(--fs-24)", "var(--fs-32)", "var(--fs-48)"]) {
    assert.equal(css.includes(token), true, token);
  }
  assert.match(css, /\.rio-vis15 \.rio-hero h1[^{]*\{[^}]*font-size:\s*var\(--fs-32\)/);
  assert.match(css, /min-width:\s*768px\)[\s\S]*font-size:\s*var\(--fs-48\)/);
  assert.match(css, /gap:\s*16px/);
  assert.match(css, /min-height:\s*44px/);
  assert.equal(css.includes("font-size: 13px"), false);
  assert.equal(/\b(score|probability|readiness)\b/.test(css), false);
});

test("the photos crop to the track and the blocks, and motion is opacity and transform", () => {
  assert.equal(ABOUT_CROP, "center 46%");
  assert.equal(CREATORS_CROP, "center 58%");
  assert.match(css, /background-position:\s*center 46%/);
  assert.match(css, /object-fit:\s*cover/);
  assert.match(css, /object-position:\s*center 58%/);
  assert.match(css, /animation-duration:\s*var\(--rio-dur-fade\)/);
  assert.match(css, /transition-property:\s*transform/);
  assert.match(css, /transition-duration:\s*var\(--rio-dur-fade\)/);
  assert.match(css, /prefers-reduced-motion:\s*reduce/);
  assert.match(globals, /transition: transform var\(--rio-dur-m\) var\(--rio-ease-move\)/);
});

test("each of these pages carries the vis-15 sheet", () => {
  for (const path of pages) {
    const source = readFileSync(new URL(path, import.meta.url), "utf8");
    assert.equal(source.includes("VIS15"), true, path);
    assert.equal(source.includes("vis-15.css"), true, path);
  }
});

test("one primary per state, and the 404 heading stays", () => {
  assert.equal(aboutAccountClass(true, "create"), "rio-primary");
  assert.equal(aboutAccountClass(true, "sign-in"), "rio-secondary");
  assert.equal(aboutAccountClass(false, "create"), "rio-secondary");
  assert.equal(profileSaveClass("pace"), "rio-primary");
  assert.equal(profileSaveClass("goal"), "rio-secondary");
  assert.equal(settingsSubmitClass("password", false), "rio-primary");
  assert.equal(settingsSubmitClass("email", false), "rio-secondary");
  assert.equal(settingsSubmitClass("password", true), "rio-secondary");
  assert.equal(adminActionClass("season"), "rio-primary");
  assert.equal(adminActionClass("photos"), "rio-secondary");
  assert.equal(reviewPublishClass(0), "rio-primary");
  assert.equal(reviewPublishClass(1), "rio-secondary");
  assert.match(about, /aboutAccountClass\(prompts, "create"\)/);
  assert.match(about, /aboutAccountClass\(prompts, "sign-in"\)/);
  assert.match(profile, /profileSaveClass\("pace"\)/);
  assert.match(profile, /profileSaveClass\("goal"\)/);
  assert.match(settings, /settingsSubmitClass\("password"/);
  assert.match(settings, /settingsSubmitClass\("email"/);
  assert.match(admin, /adminActionClass\("season"\)/);
  assert.match(admin, /adminActionClass\("photos"\)/);
  assert.match(reviews, /reviewPublishClass\(index\)/);
  assert.match(missing, /<h1>Page not found<\/h1>/);
  assert.match(missing, /className="rio-primary rio-missing-home"/);
});

test("the hype sweep leaves the Streamlit creators sentences in place", () => {
  assert.match(creatorsCopy, /Built by a runner, for runners\./);
  assert.match(creatorsCopy, /exploding out of the starting blocks/);
  assert.match(creatorsCopy, /Every rep has a reason\./);
  const owned = [about, creators, settings, profile, admin, reviews, missing].join("\n");
  for (const word of ["amazing", "incredible", "seamless", "effortless", "revolutionary", "world-class", "unleash"]) {
    assert.equal(owned.toLowerCase().includes(word), false, word);
  }
});
