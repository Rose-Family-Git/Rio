import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { legalPlainText, PRIVACY, TERMS } from "./legal-copy.ts";

test("UX-03 legal pages drop jargon and keep a 720px column", () => {
  const privacy = legalPlainText(PRIVACY);
  const terms = legalPlainText(TERMS);
  for (const text of [privacy, terms]) {
    assert.equal(text.includes("Supabase"), false);
    assert.equal(text.includes("heart_rate"), false);
    assert.equal(text.includes("ACTIVITY:READ"), false);
  }
  assert.match(privacy, /our account provider/);
  assert.match(privacy, /your heart-rate settings/);
  assert.match(privacy, /read-only access to your completed activities/);
  const css = readFileSync(new URL("../app/legal.css", import.meta.url), "utf8");
  assert.match(css, /max-width:\s*720px/);
  assert.match(css, /white-space:\s*nowrap/);
});

test("UX-03 home, review, loading, and account menu stay in the source", () => {
  const home = readFileSync(new URL("../components/HomeView.tsx", import.meta.url), "utf8");
  const plan = readFileSync(new URL("../components/PlanView.tsx", import.meta.url), "utf8");
  const nav = readFileSync(new URL("../components/Nav.tsx", import.meta.url), "utf8");
  const review = readFileSync(new URL("../components/ReviewForm.tsx", import.meta.url), "utf8");
  const username = readFileSync(new URL("../components/UsernameFinish.tsx", import.meta.url), "utf8");
  const libraryLoad = readFileSync(new URL("../app/library/loading.tsx", import.meta.url), "utf8");
  const planLoad = readFileSync(new URL("../app/plan/loading.tsx", import.meta.url), "utf8");
  assert.match(home, /800\{"\\u00A0"\}m/);
  assert.match(home, /Edit goal/);
  assert.equal(home.includes("rio-quick"), false);
  assert.match(plan, /Edit goal/);
  assert.match(plan, /href="\/guide"/);
  assert.match(nav, /href: "\/guide"/);
  assert.match(review, /leaveHref="\/review"/);
  assert.match(username, /Back/);
  assert.match(username, /Close/);
  assert.match(libraryLoad, /PageSkeleton/);
  assert.match(planLoad, /PageSkeleton/);
});
