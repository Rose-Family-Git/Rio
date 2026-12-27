import { expect, test } from "@playwright/test";

test("privacy uses the four sizes and a button color change does not fade", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto("/privacy");
  const phone = page.getByRole("heading", { level: 1, name: "Privacy policy" });
  await expect(phone).toBeVisible();
  await expect(phone).toHaveCSS("font-size", "32px");
  const link = page.locator(".rio-legal-contents a").first();
  const linkBox = await link.boundingBox();
  expect(linkBox?.height).toBeGreaterThanOrEqual(44);

  await page.setViewportSize({ width: 768, height: 1024 });
  await expect(phone).toHaveCSS("font-size", "48px");

  await page.goto("/sign-in");
  const button = page.getByRole("button", { name: "Log in" });
  const property = await button.evaluate((el) => getComputedStyle(el).transitionProperty);
  expect(property).toBe("transform");
});

test("reduced motion does not fade color", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/privacy");
  const body = await page.locator("body").evaluate((el) => getComputedStyle(el).transitionProperty);
  expect(body).toBe("none");
  const heading = page.getByRole("heading", { level: 1, name: "Privacy policy" });
  await expect(heading).toBeVisible();
  const opacity = await heading.evaluate((el) => getComputedStyle(el).opacity);
  expect(Number(opacity)).toBeGreaterThan(0.99);
});

test("the 800 table heading is 32px on a phone and the page does not scroll sideways", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 700 });
  await page.goto("/tools/800");
  const heading = page.getByRole("heading", { name: "800 splits" });
  const size = await heading.evaluate((node) => Number.parseFloat(getComputedStyle(node).fontSize));
  expect(size).toBeGreaterThanOrEqual(32);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
  const home = page.getByRole("link", { name: "RIO", exact: true });
  const box = await home.boundingBox();
  expect(box?.height).toBeGreaterThanOrEqual(44);
});
