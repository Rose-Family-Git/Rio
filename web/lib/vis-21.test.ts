import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

test("SV1-SV4 landing, one phone bar, account menu, and auth width stay in the CSS", () => {
  const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
  const enhance = readFileSync(new URL("../app/enhance.css", import.meta.url), "utf8");
  const nav = readFileSync(new URL("../components/Nav.tsx", import.meta.url), "utf8");

  assert.match(enhance, /\.rio-splash \.rio-brand-owned \{[\s\S]*?color: #fff;/);
  assert.match(enhance, /\.rio-splash \.rio-brand-owned \{[\s\S]*?font-size: 16px;/);
  assert.match(enhance, /@media \(min-width: 1024px\) \{[\s\S]*?\.rio-splash-actions \{[\s\S]*?position: absolute;/);
  assert.match(css, /--rio-bottom-bar: 56px;/);
  assert.match(css, /\.rio-subnav \{[\s\S]*?bottom: calc\(var\(--rio-bottom-bar\) \+ env\(safe-area-inset-bottom\)\);/);
  assert.match(css, /\.rio-links \{[\s\S]*?height: calc\(var\(--rio-bottom-bar\) \+ env\(safe-area-inset-bottom\)\);/);
  assert.match(nav, /aria-controls="rio-account-menu"/);
  assert.match(nav, /Settings[\s\S]*?Profile[\s\S]*?Start session[\s\S]*?Log out/);
  assert.match(css, /--auth-card: 28rem;/);
  assert.match(css, /\.rio-auth-card \{[\s\S]*?width: min\(100%, var\(--auth-card\)\);/);
  assert.match(css, /\.rio-auth-card input,[\s\S]*?width: 100%;/);
});
