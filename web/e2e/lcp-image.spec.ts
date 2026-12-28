import { expect, test } from "@playwright/test";
import { LCP_IMAGE } from "../lib/lcp-image";

test("the landing HTML preloads the splash photo before CSS", async ({ request }) => {
  const response = await request.get("/");
  expect(response.status()).toBe(200);
  const html = await response.text();
  expect(html).toContain('rel="preload"');
  expect(html).toContain('as="image"');
  expect(html).toContain(LCP_IMAGE.src);
  expect(html).toContain(LCP_IMAGE.srcSet);
  expect(html.toLowerCase()).toContain('fetchpriority="high"');
  expect(html).toContain('class="rio-splash-photo"');
  expect(html).toContain(`src="${LCP_IMAGE.src}"`);
});

test("the signed-out landing paints the preloaded photo", async ({ page }) => {
  await page.goto("/");
  const photo = page.locator(".rio-splash-photo");
  await expect(photo).toBeVisible();
  await expect(photo).toHaveAttribute("fetchpriority", "high");
  const src = await photo.evaluate((node) => (node as HTMLImageElement).currentSrc);
  expect(src).toMatch(/hero-track-curve(-800|-1280)?\.webp$/);
  const position = await photo.evaluate((node) => getComputedStyle(node).objectPosition);
  expect(position.startsWith("50%") || position === "center" || position.startsWith("62%")).toBe(true);
});
