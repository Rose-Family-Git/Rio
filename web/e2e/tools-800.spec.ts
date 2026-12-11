import { expect, test } from "@playwright/test";

test("the static table is in the HTML with JavaScript off", async ({ request }) => {
  const response = await request.get("/tools/800");
  expect(response.status()).toBe(200);
  const html = await response.text();
  expect(html).toContain("<table");
  expect(html).toContain("800 splits");
  expect(html).toContain("27.5");
  expect(html).toContain("58.0");
  expect(html).toContain("1:29.0");
  expect(html).toContain("2:00.0");
  expect(html).toContain("Go out in 58.0, close in 62.0.");
  expect(html).toContain("400 rough range");
  expect(html).toContain("600 rough range");
  expect(html).toContain("57.0 to 59.0");
  expect(html).toContain("1:28.0 to 1:30.0");
  expect(html).toContain('data-reason="pace_race_split_goal tool_800_rough_range"');
  expect(html).not.toContain("<form");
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
  await expect(page.getByRole("table")).toBeVisible();
  const twoMinute = page.locator("#t800-120");
  await expect(twoMinute).toContainText("2:00.0");
  await expect(twoMinute).toContainText("27.5");
  await expect(twoMinute).toContainText("57.0 to 59.0");
  await expect(twoMinute).toContainText("1:28.0 to 1:30.0");
  await page.getByRole("link", { name: "1:50.0" }).click();
  await expect(page.locator("#t800-110")).toBeInViewport();
  expect(api).toEqual([]);
  expect(writes).toEqual([]);

  await page.setViewportSize({ width: 320, height: 700 });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
  await expect(page.getByRole("heading", { name: "800 splits" })).toBeVisible();
  await expect(page.locator("#t800-120")).toContainText("57.0 to 59.0");
});
