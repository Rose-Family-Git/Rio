import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { BODY_HIT_PX, hitSpanUnits } from "./body-hit.ts";
import { easyPaceField } from "./easy-field.ts";
import { PACE_ERROR } from "./profile.ts";
import { recoveryPrimary } from "./recovery-primary.ts";
import { usualLongError } from "./usual-long.ts";

const css = readFileSync(new URL("../app/enhance.css", import.meta.url), "utf8");
const body = readFileSync(new URL("../components/BodyMap.tsx", import.meta.url), "utf8");
const easy = readFileSync(new URL("../components/EasyPace.tsx", import.meta.url), "utf8");
const stretch = readFileSync(new URL("../components/StretchView.tsx", import.meta.url), "utf8");
const recovery = readFileSync(new URL("../components/RecoveryView.tsx", import.meta.url), "utf8");
const fixtures = readFileSync(new URL("../components/FixtureViews.tsx", import.meta.url), "utf8");

const vis = css.slice(css.indexOf("/* VIS-14."));

function slice(source: string, start: string, end: string): string {
  const from = source.indexOf(start);
  const to = end ? source.indexOf(end, from + start.length) : source.length;
  assert.ok(from !== -1 && to !== -1, start);
  return source.slice(from, to);
}

test("a short body-map span grows to 44px and a long span stays", () => {
  assert.equal(BODY_HIT_PX, 44);
  const grown = hitSpanUnits(10, 100, 100);
  assert.ok(grown * (100 / 100) >= 44);
  assert.equal(hitSpanUnits(80, 100, 100), 80);
  assert.equal(hitSpanUnits(10, 4, 100), 10);
  assert.equal(hitSpanUnits(10, 100, 0), 10);
  assert.equal(hitSpanUnits(-1, 200, 400), -1);
  const phone = hitSpanUnits(20, 320, 430);
  assert.ok(phone * (320 / 430) >= 44);
  assert.equal(/\b(score|probability|readiness)\b/.test(JSON.stringify(hitSpanUnits(10, 100, 100))), false);
});

test("the stretch map draws a 44px pad and the legend target is 44px", () => {
  assert.match(body, /className="rio-hit-pad"/);
  assert.match(body, /hitSpanUnits/);
  assert.equal(body.includes("rio-region-hit"), false);
  assert.match(vis, /\.page-stretch\.rio-v3 \.rio-hit-pad[^{]*\{[^}]*pointer-events:\s*all/);
  assert.match(vis, /\.page-stretch\.rio-v3 \.rio-body-legend button[^{]*\{[^}]*min-width:\s*44px/);
  assert.match(vis, /\.page-stretch\.rio-v3 \.rio-body-legend button[^{]*\{[^}]*min-height:\s*44px/);
});

test("these pages use the four type sizes on a 16px rhythm", () => {
  for (const token of ["var(--fs-16)", "var(--fs-24)", "var(--fs-32)", "var(--fs-48)"]) {
    assert.equal(vis.includes(token), true, token);
  }
  assert.match(vis, /\.page-stretch\.rio-v3 \.rio-hero h1[^{]*\{[^}]*font-size:\s*var\(--fs-32\)/);
  assert.match(vis, /\.page-stretch\.rio-v3 \.rio-hero h1[^{]*\{[^}]*font-size:\s*var\(--fs-48\)/);
  assert.match(vis, /\.page-easy \.rio-easy h1[^{]*\{[^}]*font-size:\s*var\(--fs-32\)/);
  assert.match(vis, /\.page-easy \.rio-easy h1[^{]*\{[^}]*font-size:\s*var\(--fs-48\)/);
  assert.match(vis, /\.page-fixture \.rio-hero h1[^{]*\{[^}]*font-size:\s*var\(--fs-32\)/);
  assert.match(vis, /\.page-fixture \.rio-hero h1[^{]*\{[^}]*font-size:\s*var\(--fs-48\)/);
  assert.match(vis, /gap:\s*16px/);
  assert.match(vis, /min-height:\s*44px/);
  assert.match(vis, /\.page-easy \.rio-primary[^{]*\{[^}]*min-height:\s*48px/);
});

test("easy-pace sentences sit under one field, and a save failure stays on the banner", () => {
  assert.equal(easyPaceField(PACE_ERROR), "pace");
  assert.equal(easyPaceField(usualLongError("miles")), "usual");
  assert.equal(easyPaceField(usualLongError("km")), "usual");
  assert.equal(easyPaceField("Easy pace could not be saved."), "");
  assert.equal(easyPaceField(""), "");
  assert.equal((easy.match(/className="rio-primary"/g) ?? []).length, 1);
  assert.match(easy, /className="page-plain page-easy"/);
  const pace = slice(easy, 'htmlFor="easy-pace"', 'htmlFor="usual-long"');
  const usual = slice(easy, 'htmlFor="usual-long"', "<fieldset>");
  assert.ok(pace.indexOf('id="easy-pace"') < pace.indexOf('id="easy-pace-error"'));
  assert.ok(usual.indexOf('id="usual-long"') < usual.indexOf('id="usual-long-error"'));
  assert.match(easy, /easyPaceField\(error\)/);
});

test("a recovery issue has one forward primary, and stretch rows keep one action", () => {
  assert.equal(recoveryPrimary({ marked: false, bone: false, waiting: false }), "select");
  assert.equal(recoveryPrimary({ marked: false, bone: true, waiting: true }), "select");
  assert.equal(recoveryPrimary({ marked: true, bone: false, waiting: true }), "check-in");
  assert.equal(recoveryPrimary({ marked: true, bone: true, waiting: true }), "");
  assert.equal(recoveryPrimary({ marked: true, bone: false, waiting: false }), "");
  assert.match(recovery, /recoveryPrimary\(/);
  assert.match(stretch, /item\.done \? "rio-secondary" : "rio-primary"/);
  assert.match(stretch, /pickedSpot\?\.severity === "mild" \? "rio-primary" : "rio-secondary"/);
  assert.match(stretch, /pickedSpot\?\.severity === "moderate" \? "rio-primary" : "rio-secondary"/);
  assert.match(stretch, /pickedSpot\?\.severity === "sharp" \? "rio-primary" : "rio-secondary"/);
});

test("Next and Decisions put a load error under the picker", () => {
  const next = slice(fixtures, "export function NextView", "export function DecisionsView");
  const decisions = slice(fixtures, "export function DecisionsView", "export function LedgerView");
  assert.ok(next.indexOf('id="next-session"') < next.indexOf('id="next-error"'));
  assert.ok(decisions.indexOf('id="decisions-planned"') < decisions.indexOf('id="decisions-error"'));
  assert.match(vis, /\.page-fixture \.rio-file select[^{]*\{[^}]*min-height:\s*44px/);
});
