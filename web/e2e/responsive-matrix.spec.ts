import { expect, test } from "@playwright/test";

/** Phone, tablet, and desktop gutters from the landing stylesheet. */
const MATRIX = [
  { name: "phone", width: 360, height: 740 },
  { name: "tablet", width: 768, height: 1024 },
  { name: "desktop", width: 1280, height: 800 },
] as const;

const PAGES = ["/", "/about", "/sign-in", "/create-account", "/create-account/thanks", "/privacy", "/terms"] as const;

for (const viewport of MATRIX) {
  for (const path of PAGES) {
    test(`${path} stays inside the ${viewport.name} width (${viewport.width})`, async ({ page }) => {
      await page.setViewportSize({ width: viewport.width, height: viewport.height });
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      const box = await page.evaluate(() => ({
        scroll: document.documentElement.scrollWidth,
        client: document.documentElement.clientWidth,
      }));
      expect(box.scroll, `${path} at ${viewport.width}`).toBeLessThanOrEqual(box.client + 1);
    });
  }
}
