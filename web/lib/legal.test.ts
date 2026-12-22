import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { INTERVALS_DISCONNECT, INTERVALS_NOT_OFFERED, LEGAL_INTERVALS_PERMISSION } from "./intervals-permission.ts";
import { PRIVACY, TERMS, legalPlainText } from "./legal-copy.ts";
import { ONE_MESSAGE } from "./product-message.ts";

const pages = [PRIVACY, TERMS];

test("TB-53 published the pages, so privacy and terms render no draft banner", () => {
  const doc = readFileSync(new URL("../components/LegalDocument.tsx", import.meta.url), "utf8");
  const css = readFileSync(new URL("../app/legal.css", import.meta.url), "utf8");
  assert.equal(doc.includes("DRAFT"), false);
  assert.equal(doc.includes("rio-legal-draft"), false);
  assert.equal(doc.includes("not in effect"), false);
  assert.equal(css.includes("DRAFT"), false);
  assert.equal(css.includes("rio-legal-draft"), false);
  assert.match(css, /no draft banner/);
});

test("privacy and terms name the operator and carry no draft banner", () => {
  for (const page of pages) {
    const text = legalPlainText(page);
    assert.equal(/\bDRAFT\b/.test(text), false);
    assert.equal(/\bdraft\b/i.test(text), false);
    assert.equal(/not in effect/i.test(text), false);
    assert.equal(text.includes("Short notes from a model"), false);
    assert.equal(text.includes("For review"), false);
    assert.equal(text.includes("Jay"), false);
    assert.match(text, /Chase Rose, an individual/);
    assert.match(text, /The legal and privacy contact is riorunning\.app@gmail\.com/);
    assert.match(text, /The governing law chosen here is the law of the State of California/);
    assert.equal(text.includes("[COMPANY NAME]"), false);
    assert.equal(text.includes("[CONTACT EMAIL]"), false);
    assert.equal(text.includes("chasejrose5"), false);
    assert.equal(text.includes("Inc."), false);
    assert.equal(text.includes("mailing address"), false);
    assert.equal(text.includes("street address"), false);
    assert.equal(/\bcourt\b/i.test(text), false);
    assert.equal(/\d{1,5} .+(Street|Avenue|Blvd)/i.test(text), false);
  }
});

test("the privacy draft matches the account, cookie, and activity sources", () => {
  const text = legalPlainText(PRIVACY);
  for (const phrase of [
    "rio_hosted",
    "HttpOnly",
    "SameSite=Lax",
    "our account provider",
    "Delete my account",
    "The stored Strava tables are removed",
    "If a watch sends runs to Strava, and Strava sends them to Intervals.icu, Rio does not get those runs.",
    "file you upload",
    "does not send an email that the delete finished",
    "sessionStorage",
    "800",
    "Google's sign-in script loads only after you tap Continue with Google",
    "email and name for the account you pick",
    "g_state cookie",
    "rio-analytics",
    "Google Analytics 4",
    "Decline stores that choice and loads no analytics script",
    "https://www.googletagmanager.com",
    LEGAL_INTERVALS_PERMISSION,
    INTERVALS_DISCONNECT,
    INTERVALS_NOT_OFFERED,
    "RIO reads those activities so your runs can be shown with your plan",
    "stored with your account by our account provider",
    "your heart-rate settings",
    "read-only access to your completed activities",
    "Those activities and that token stay until you disconnect Intervals.icu or delete the account",
    "A run from a Garmin device is shown as Garmin",
    "device model when the model is known",
    "Public username",
    "A public username is separate from the name on the account",
    "Keep my review",
    "The box starts unchecked",
    "Your username and self-reported 800 are removed",
    "the review leaves the public page",
    "one review (the text and an optional self-reported 800)",
  ]) {
    assert.match(text, new RegExp(phrase.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
  }
  assert.equal(text.includes("Log in and Create account load Google's sign-in script and fonts"), false);
  assert.equal(text.includes("does not load a third-party analytics script"), false);
  assert.equal(text.includes("goal probability"), true);
  assert.equal(/activity:read_all/.test(text), false);
  assert.equal(/we sell your data/i.test(text), false);
  for (const hidden of [
    "RIO_EXPLAIN_API_KEY",
    "RIO_EXPLAIN_MODEL",
    "RIO_EXPLAIN_BASE_URL",
    "RIO_INSIGHT_LOG_PATH",
    "insight_log",
    "strava_tokens",
    "app_sessions",
    "stretch_completions",
    "sore_spots",
    "strava_activities",
    "strava_oauth",
    "season_state",
    "seven-day",
    "GDPR",
    "section 6.2",
    "section 6.5",
    "section 7.3",
    "June 1, 2026",
  ]) {
    assert.equal(text.toLowerCase().includes(hidden.toLowerCase()), false, hidden);
  }
});

test("contents links and the legal wordmark are 44px targets", () => {
  const css = readFileSync(new URL("../app/legal.css", import.meta.url), "utf8");
  const fonts = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
  assert.match(css, /\.rio-legal-contents a[\s\S]*?min-height:\s*44px/);
  assert.match(css, /\.page-legal main\s*\{[^}]*max-width:\s*720px/);
  assert.match(css, /\.page-legal main\s*\{[^}]*width:\s*100%/);
  assert.match(css, /white-space:\s*nowrap/);
  assert.match(css, /\.rio-legal-top a[\s\S]*?min-height:\s*44px/);
  assert.match(fonts, /font-family:\s*"Manrope Fallback"[\s\S]*?size-adjust:/);
});

test("the privacy draft states the age line and drops the filled-in open items", () => {
  const text = legalPlainText(PRIVACY);
  assert.match(text, /RIO is not directed to children under 13/);
  assert.match(text, /If RIO learns that a user is under 13, the account will be deleted on request/);
  assert.match(text, /does not ask for a birth date/);
  assert.equal(text.includes("Still open"), false);
  assert.equal(/not decided/i.test(text), false);
});

test("the terms draft states the age minimum and the Using Rio rules", () => {
  const text = legalPlainText(TERMS);
  assert.match(text, /Users must be at least 13/);
  assert.match(text, /Rio is for people 13 and older/);
  assert.match(text, /When you create an account, you confirm that you are at least 13/);
  assert.match(text, /You must be at least 13 to use Rio/);
  assert.match(text, /Rio is free while it is in beta/);
  assert.match(text, /Rio is provided as it is/);
  assert.equal(text.includes("Still open"), false);
  assert.equal(text.includes("none is decided"), false);
  assert.equal(text.includes("No age rule is enforced"), false);
  assert.equal(text.includes("does not block signup by age"), false);
  assert.equal(text.includes("No price, warranty, liability cap, or refund rule is decided here"), false);
  assert.equal(TERMS.sections.some((section) => section.title === "Strava" || section.id === "strava"), false);
  assert.equal(TERMS.sections.some((section) => section.id === "rules" && section.title === "Using Rio"), true);
  assert.equal(TERMS.sections.some((section) => section.id === "age" && section.title === "Age"), true);
  assert.equal(text.includes("age minimum"), false);
  assert.equal(text.includes("street address"), false);
});

test("teams paragraphs name the 18+ link, the coach role, and the read limit", () => {
  const privacy = legalPlainText(PRIVACY);
  const terms = legalPlainText(TERMS);
  for (const phrase of [
    "both confirm that you are 18 or older",
    "Signup leaves the role athlete",
    "sets the coach role by hand",
    "You cannot grant that role to yourself",
    "separate gate from the coach role",
    "Heart rate, injury areas, injury completions, and sore spots stay off",
    "Those toggles start off",
    "not shown to a coach",
    "None of those changes a mark",
    "until you accept it",
    "The join code is not stored",
    "The coach view does not show a goal probability or a readiness score",
  ]) {
    assert.match(privacy, new RegExp(phrase.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
  }
  for (const phrase of [
    "A team link exists only when you and the coach both confirm that you are 18 or older",
    "The operator sets the coach role by hand",
    "You cannot set that role yourself",
    "A coach exercise does not change a mark",
    "Using Teams does not make these terms a contract",
  ]) {
    assert.match(terms, new RegExp(phrase.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
  }
  assert.equal(terms.includes("Strava"), false);
  const view = readFileSync(new URL("../components/AdminView.tsx", import.meta.url), "utf8");
  assert.match(view, /Membership cannot be edited here/);
  assert.equal(view.includes("Remove from team"), false);
  assert.equal(view.includes("adminMembership"), true);
  assert.equal(/\b(score|probability|readiness)\b/.test(view), false);
});

test("the terms draft does not invent a contract", () => {
  const text = legalPlainText(TERMS);
  assert.match(text, /does not make it a contract/);
  assert.match(text, /one public review/);
  assert.match(text, /Keep my review/);
  assert.match(text, /self-reported/);
  assert.equal(text.includes("activity:read_all"), false);
  assert.equal(text.includes("ACTIVITY:WRITE"), false);
  assert.equal(text.includes("WELLNESS:READ"), false);
  assert.equal(text.includes("ACTIVITY:READ"), false);
  assert.match(text, /read-only access to your completed activities/);
  assert.match(text, new RegExp(ONE_MESSAGE));
  assert.equal(/you agree to/i.test(text), false);
  assert.equal(text.includes("reviewed by a lawyer"), false);
  assert.equal(text.includes("Still open"), false);
});
