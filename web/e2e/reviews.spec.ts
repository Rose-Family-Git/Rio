import { expect, test } from "@playwright/test";

test("a signed-out visitor can read reviews without a script", async ({ request }) => {
  const response = await request.get("/reviews");
  expect(response.status()).toBe(200);
  const html = await response.text();
  expect(html).toContain("<h1");
  expect(html).toContain("Reviews");
  expect(html).toContain('<p class="rio-reviews-empty">No reviews yet.</p>');
  expect(html).toContain('href="/reviews?sort=oldest"');
  expect(html).toContain('href="/reviews?sort=fastest"');
  expect(html).toContain('href="/reviews?sort=slowest"');
  expect(html).toContain('aria-current="page"');
  expect(html).toContain("self-reported");
  expect(html).not.toContain('"readiness"');
  expect(html).not.toContain('"probability"');
  expect(html).not.toContain('"score"');

  const oldest = await request.get("/reviews?sort=oldest");
  expect(oldest.status()).toBe(200);
  const sorted = await oldest.text();
  expect(sorted).toContain("No reviews yet.");
  expect(sorted).toContain('href="/reviews?sort=oldest"');
});

test("sort links change the page without a client handler", async ({ page }) => {
  await page.goto("/reviews");
  await expect(page.getByRole("heading", { name: "Reviews", level: 1 })).toBeVisible();
  await expect(page.getByText("No reviews yet.")).toBeVisible();
  await expect(page).toHaveURL(/\/reviews$/);
  await page.getByRole("link", { name: "Oldest" }).click();
  await expect(page).toHaveURL(/\/reviews\?sort=oldest$/);
  await expect(page.getByText("No reviews yet.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Log in" })).toBeVisible();
});
