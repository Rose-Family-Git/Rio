import { expect, test } from "@playwright/test";

test("a signed-out visitor can read reviews without a script", async ({ request }) => {
  const response = await request.get("/reviews");
  expect(response.status()).toBe(200);
  const html = await response.text();
  expect(html).toContain("<h1");
  expect(html).toContain("Reviews");
  expect(html).toContain('<p class="rio-reviews-empty">No reviews yet.</p>');
  expect(html).not.toContain('href="/reviews?sort=oldest"');
  expect(html).not.toContain('href="/reviews?sort=fastest"');
  expect(html).not.toContain('href="/reviews?sort=slowest"');
  expect(html).not.toContain('aria-label="Sort reviews"');
  expect(html).toContain("self-reported");
  expect(html).toContain("How reviews work");
  expect(html).toContain("Keep my review");
  expect(html).toContain("Your username and self-reported 800 are removed");
  expect(html).toContain('href="/privacy#reviews"');
  expect(html).not.toContain('"readiness"');
  expect(html).not.toContain('"probability"');
  expect(html).not.toContain('"score"');

  const oldest = await request.get("/reviews?sort=oldest");
  expect(oldest.status()).toBe(200);
  const sorted = await oldest.text();
  expect(sorted).toContain("No reviews yet.");
  expect(sorted).not.toContain('href="/reviews?sort=oldest"');
});

test("the landing stays clear below five reviews, and revalidate is not a public read", async ({ page, request }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  const home = await request.get("/");
  expect(home.status()).toBe(200);
  const html = await home.text();
  expect(html).toContain("rio-splash");
  expect(html).not.toContain("rio-reviews-landing");
  expect(html).not.toContain('"readiness"');
  expect(html).not.toContain('"probability"');
  const opened = await request.get("/revalidate-reviews");
  expect(opened.status()).toBe(404);
  const posted = await request.post("/revalidate-reviews", {
    headers: { "x-revalidate-secret": "not-a-real-secret" },
  });
  expect(posted.status()).toBe(404);

  await page.goto("/");
  await expect(page.locator(".rio-splash")).toBeVisible();
  await expect(page.locator(".rio-reviews-landing")).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Reviews" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "800m Splits" }).first()).toBeVisible();
});

test("an empty reviews page stays reachable and hides the sort links", async ({ page }) => {
  await page.goto("/reviews");
  await expect(page.getByRole("heading", { name: "Reviews", level: 1 })).toBeVisible();
  await expect(page.getByRole("heading", { name: "How reviews work" })).toBeVisible();
  await page.getByRole("link", { name: "Privacy policy" }).click();
  await expect(page).toHaveURL(/\/privacy#reviews$/);
  await expect(page.getByRole("heading", { name: "Reviews" })).toBeVisible();
  await page.goto("/reviews");
  await expect(page.getByText("No reviews yet.")).toBeVisible();
  await expect(page).toHaveURL(/\/reviews$/);
  await expect(page.getByRole("navigation", { name: "Sort reviews" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Oldest" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Log in" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Reviews" })).toHaveCount(0);
});
