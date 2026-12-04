import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { legalPlainText, PRIVACY, TERMS } from "./legal-copy.ts";
import { CREATORS_BLURB, ONE_MESSAGE, SITE_DESCRIPTION, SPLASH_LINE } from "./product-message.ts";
import { MORE_LINKS } from "./profile.ts";

const WEB = fileURLToPath(new URL("..", import.meta.url));
const SELF = fileURLToPath(import.meta.url);
const BANNED = "any runner";

function filesUnder(dir: string): string[] {
  const found: string[] = [];
  for (const name of readdirSync(dir, { withFileTypes: true })) {
    if (name.name === "node_modules" || name.name === ".next") continue;
    const path = join(dir, name.name);
    if (name.isDirectory()) found.push(...filesUnder(path));
    else if (/\.(ts|tsx|mjs|css|md)$/.test(name.name)) found.push(path);
  }
  return found;
}

test("public copy uses one message and does not say any runner", () => {
  assert.equal(ONE_MESSAGE, "an 800 app for everyone");
  const creators = MORE_LINKS.find((link) => link.href === "/creators");
  for (const text of [SPLASH_LINE, SITE_DESCRIPTION, legalPlainText(PRIVACY), legalPlainText(TERMS), creators?.blurb ?? ""]) {
    assert.equal(text.toLowerCase().includes(ONE_MESSAGE), true, text.slice(0, 120));
  }
  assert.equal(SPLASH_LINE, "An 800 app for everyone, built from your own times.");
  assert.equal(
    SITE_DESCRIPTION,
    "RIO is an 800 app for everyone, built from the times you enter and the runs you log. Your race, your plan, your result.",
  );
  assert.equal(creators?.blurb, CREATORS_BLURB);
  assert.equal(CREATORS_BLURB, "An 800 app for everyone.");

  for (const root of ["app", "components", "lib", "e2e"]) {
    for (const path of filesUnder(join(WEB, root))) {
      if (path === SELF) continue;
      const text = readFileSync(path, "utf8").toLowerCase();
      assert.equal(text.includes(BANNED), false, relative(WEB, path));
    }
  }
});
