import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { PRIVATE_PREFIXES, isPublicPath } from "./public-routes.ts";

const here = fileURLToPath(new URL(".", import.meta.url));

test("coach sign-up stays private and behind the teams flag", () => {
  assert.equal(isPublicPath("/coach-signup"), false);
  assert.ok(PRIVATE_PREFIXES.includes("/coach-signup"));
  const page = readFileSync(join(here, "../app/coach-signup/page.tsx"), "utf8");
  assert.match(page, /teamsEnabled/);
  assert.match(page, /notFound\(\)/);
  const form = readFileSync(join(here, "../components/CoachSignUpForm.tsx"), "utf8");
  assert.match(form, /Enter your name\./);
  assert.match(form, /Confirm you are 18 or older\./);
  assert.match(form, /Describe your coaching goals and background\./);
  assert.match(form, /I confirm I am 18 or older/);
  assert.equal(form.includes("email"), false);
  const view = readFileSync(join(here, "../components/CoachSignUpView.tsx"), "utf8");
  assert.match(view, /The admin has been emailed about this request\./);
  assert.match(view, /You're approved—open Coach Dashboard|You&apos;re approved—open Coach Dashboard/);
  assert.match(view, /Your coach request wasn&apos;t approved|Your coach request wasn't approved/);
  assert.match(view, /href="\/team"/);
  const queue = readFileSync(join(here, "../components/CoachRequestsQueue.tsx"), "utf8");
  assert.match(queue, /Confirm decline/);
  assert.match(queue, /Approve/);
  const admin = readFileSync(join(here, "../components/AdminView.tsx"), "utf8");
  assert.match(admin, /CoachRequestsQueue/);
  assert.match(admin, /teamsEnabled\(\)/);
  const css = readFileSync(join(here, "../components/coach-signup.css"), "utf8");
  assert.match(css, /min-height: 44px/);
  assert.match(css, /var\(--fs-16\)/);
});
