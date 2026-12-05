import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import test from "node:test";
import { FONT_PRELOADS, MANROPE_FILES } from "./fonts.ts";

test("the Next app preloads Manrope 400 and 800 and ships those files", () => {
  const layout = readFileSync(new URL("../app/layout.tsx", import.meta.url), "utf8");
  const css = [
    readFileSync(new URL("../app/globals.css", import.meta.url), "utf8"),
    readFileSync(new URL("../app/enhance.css", import.meta.url), "utf8"),
    readFileSync(new URL("../app/legal.css", import.meta.url), "utf8"),
  ].join("\n");
  const preloads = layout.match(/href="(\/fonts\/[^"]+)"/g)?.map((item) => item.slice(6, -1)) ?? [];
  assert.deepEqual(preloads, [...FONT_PRELOADS]);
  assert.equal(layout.includes("inter"), false);
  for (const file of MANROPE_FILES) {
    assert.match(css, new RegExp(`url\\("${file}"\\) format\\("woff2"\\)`));
    assert.equal(existsSync(new URL(`../../ui/static${file}`, import.meta.url)), true, file);
  }
  const faces = css.match(/@font-face \{[\s\S]*?\}/g) ?? [];
  const manrope = faces.filter((face) => face.includes("font-family: Manrope"));
  assert.equal(manrope.length, MANROPE_FILES.length);
  assert.ok(manrope.every((face) => face.includes("font-display: swap")));
  assert.equal(css.includes("/fonts/inter"), false);
  assert.equal(css.includes("fonts.googleapis.com"), false);
});
