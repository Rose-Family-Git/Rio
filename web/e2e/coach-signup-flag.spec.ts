import { expect, test } from "@playwright/test";

test("with the public teams flag off, coach sign-up is a 404", async ({ page }) => {
  const root = await page.goto("/coach-signup");
  expect(root?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Coach sign-up" })).toHaveCount(0);
});
