import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { FOCUS_CLIP_POSTER, FOCUS_CLIP_READY, FOCUS_CLIP_SRC, focusClipIsSameOrigin, focusClipReady } from "./focus-clip.ts";

test("the focus clip is a same-origin poster and file", () => {
  assert.equal(focusClipIsSameOrigin(FOCUS_CLIP_SRC), true);
  assert.equal(focusClipIsSameOrigin(FOCUS_CLIP_POSTER), true);
  assert.equal(focusClipIsSameOrigin("https://example.com/a.mp4"), false);
  assert.equal(focusClipIsSameOrigin("//cdn.example/a.mp4"), false);
  assert.equal(FOCUS_CLIP_SRC.endsWith(".mp4"), true);
  assert.equal(FOCUS_CLIP_POSTER.endsWith(".png"), true);
  assert.equal(FOCUS_CLIP_READY, false);
  assert.equal(focusClipReady(), false);
});

test("the device record is a sheet on phones, a centred card on desktop, and a 250 ms open", () => {
  const record = JSON.parse(readFileSync(new URL("../focus-device-record.json", import.meta.url), "utf8"));
  assert.equal(record.item, "TB-52");
  assert.equal(record.openMs, 250);
  assert.equal(record.video.pattern, "poster-plus-Play");
  assert.equal(record.video.mediaSrc, "'self'");
  assert.equal(record.video.src, FOCUS_CLIP_SRC);
  assert.equal(record.video.poster, FOCUS_CLIP_POSTER);
  const byDevice = new Map(record.checks.map((item: { device: string; presentation: string; openMs: number; play: string }) => [item.device, item]));
  assert.equal(byDevice.get("iPhone 13")?.presentation, "sheet");
  assert.equal(byDevice.get("Pixel 7")?.presentation, "sheet");
  assert.equal(byDevice.get("Desktop Chrome")?.presentation, "card");
  for (const item of byDevice.values()) {
    assert.equal(item.openMs, 250);
    assert.equal(item.play, "poster-then-playing");
  }
});
