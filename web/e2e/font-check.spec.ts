import { expect, test } from "@playwright/test";
import { FONT_PRELOADS } from "../lib/fonts";

const PAGES = ["/", "/privacy"] as const;

for (const path of PAGES) {
  test(`${path} loads Manrope and does not request Inter`, async ({ page }) => {
    const fonts: string[] = [];
    page.on("request", (request) => {
      const url = new URL(request.url());
      if (url.pathname.startsWith("/fonts/")) fonts.push(url.pathname);
    });
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    const preloads = await page.locator('link[rel="preload"][as="font"]').evaluateAll((nodes) =>
      nodes.map((node) => node.getAttribute("href")),
    );
    expect(preloads).toEqual([...FONT_PRELOADS]);
    const family = await page.locator("h1").first().evaluate((node) => getComputedStyle(node).fontFamily);
    expect(family.startsWith("Manrope")).toBe(true);
    expect(fonts).toEqual(expect.arrayContaining([...FONT_PRELOADS]));
    expect(fonts.some((file) => file.includes("inter"))).toBe(false);
    expect(fonts.every((file) => file.startsWith("/fonts/manrope-") && file.endsWith(".woff2"))).toBe(true);
  });
}
