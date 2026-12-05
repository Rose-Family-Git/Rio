import { expect, test } from "@playwright/test";

test("with the public teams flag off, every /teams path is a 404", async ({ page }) => {
  const root = await page.goto("/teams");
  expect(root?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Teams" })).toHaveCount(0);
  await expect(page.getByText("Coach mode")).toHaveCount(0);

  const nested = await page.goto("/teams/roster");
  expect(nested?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Teams" })).toHaveCount(0);

  const team = await page.goto("/team");
  expect(team?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Team", exact: true })).toHaveCount(0);
  await expect(page.getByText("Roster")).toHaveCount(0);
});
