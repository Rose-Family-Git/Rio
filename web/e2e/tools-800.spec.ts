import { expect, test } from "@playwright/test";

test("the static table is in the HTML with JavaScript off", async ({ request }) => {
  const response = await request.get("/tools/800");
  expect(response.status()).toBe(200);
  const html = await response.text();
  expect(html).toContain("800 splits");
  expect(html).toContain("GOAL 800M");
  expect(html).toContain("Turn on JavaScript to see splits.");
  expect(html).not.toContain("<table");
  expect(html).not.toContain("400 rough range");
  expect(html).not.toContain("Show splits");
  expect(html).toContain("Build a full 800m plan");
  expect(html).toContain('href="/create-account"');
  expect(html).not.toContain('"readiness"');
  expect(html).not.toContain('"probability"');
  expect(html).not.toContain('"score"');
});

test("the sitemap lists the page and a visit sends nothing to the API", async ({ page }) => {
  const map = await page.goto("/sitemap.xml");
  expect(map?.status()).toBe(200);
  const xml = await page.content();
  expect(xml).toContain("https://www.riorunning.com/tools/800");

  const api: string[] = [];
  const writes: string[] = [];
  page.on("request", (req) => {
    const url = new URL(req.url());
    if (url.port === "8000") api.push(`${req.method()} ${url.pathname}`);
    if (req.method() !== "GET" && req.method() !== "HEAD") writes.push(`${req.method()} ${url.pathname}`);
  });
  const response = await page.goto("/tools/800");
  expect(response?.status()).toBe(200);
  await expect(page.getByRole("heading", { name: "800 splits" })).toBeVisible();
  await expect(page.getByRole("table")).toHaveCount(0);
  await page.getByLabel("Goal 800m").fill("2:00.0");
  await expect(page.getByText("27.5")).toBeVisible();
  await expect(page.getByText("58.0")).toBeVisible();
  await expect(page.getByText("1:29.0")).toBeVisible();
  await expect(page.getByText("2:00.0").first()).toBeVisible();
  expect(api).toEqual([]);
  expect(writes).toEqual([]);

  await page.setViewportSize({ width: 320, height: 700 });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
  await expect(page.getByRole("heading", { name: "800 splits" })).toBeVisible();
});

test("desktop widths keep the Call column and center the table", async ({ page }) => {
  for (const width of [1024, 1280, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/tools/800");
    await expect(page.getByRole("columnheader", { name: "Call" })).toHaveCount(0);
    const card = page.locator(".rio-tool-card-live");
    const box = await card.boundingBox();
    expect(box).toBeTruthy();
    if (box) {
      const left = box.x;
      const right = width - (box.x + box.width);
      expect(Math.abs(left - right)).toBeLessThanOrEqual(2);
    }
  }
});

test("a custom time with tenths shows splits and the plan link stays on the page", async ({ page }) => {
  await page.goto("/tools/800");
  await page.getByLabel("Goal 800m").fill("2:02.9");
  await expect(page.getByText("28.1")).toBeVisible();
  await expect(page.getByText("59.4")).toBeVisible();
  await expect(page.getByText("1:31.2")).toBeVisible();
  await expect(page.getByText("2:02.9").first()).toBeVisible();
  await expect(page.getByRole("link", { name: "Build a full 800m plan →" })).toHaveAttribute("href", "/create-account");
  await expect(page.getByRole("table")).toHaveCount(0);
  await page.getByLabel("Goal 800m").fill("1:20.0");
  await expect(page.getByText("Enter an 800 time from 1:30.0 through 4:10.0, with tenths if you have them.")).toBeVisible();
});
