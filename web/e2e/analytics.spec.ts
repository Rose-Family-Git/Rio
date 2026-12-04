import { expect, test } from "@playwright/test";
import { E2E_GA_ID } from "./analytics-id";

const GOOGLE = /googletagmanager|google-analytics|google\.com|gstatic|doubleclick|googlesyndication|googleadservices/;

function watchGoogle(page: import("@playwright/test").Page) {
  const hits: string[] = [];
  page.on("request", (request) => {
    if (GOOGLE.test(request.url())) hits.push(request.url());
  });
  return hits;
}

test.describe("no stored choice", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test("no Google request before consent, and decline stores the choice", async ({ page }) => {
    const hits = watchGoogle(page);
    await page.route(GOOGLE, (route) => route.abort());
    await page.goto("/privacy");
    const banner = page.getByRole("region", { name: "Analytics" });
    await expect(banner).toBeVisible();
    await expect(banner.getByRole("button", { name: "Decline" })).toBeVisible();
    await expect(banner.getByRole("button", { name: "Accept" })).toBeVisible();
    expect(await page.locator('script[src*="googletagmanager"]').count(), "script before a choice").toBe(0);
    expect(hits, "before a choice").toEqual([]);

    await banner.getByRole("button", { name: "Decline" }).click();
    await expect(banner).toHaveCount(0);
    await expect.poll(() => page.evaluate(() => localStorage.getItem("rio-analytics"))).toBe("declined");
    expect(hits, "after decline").toEqual([]);
    expect(await page.locator('script[data-rio-gtag]').count()).toBe(0);

    await page.reload();
    await expect(page.getByRole("heading", { name: "Privacy policy" })).toBeVisible();
    await expect(page.getByRole("region", { name: "Analytics" })).toHaveCount(0);
    expect(hits, "after reload").toEqual([]);
    expect(await page.locator('script[data-rio-gtag]').count()).toBe(0);
  });

  test("accept loads the Google tag and nothing before the click", async ({ page }) => {
    const hits = watchGoogle(page);
    await page.route(GOOGLE, (route) =>
      route.fulfill({ status: 200, contentType: "application/javascript", body: "/* gtag stub */" }),
    );
    await page.goto("/privacy");
    const banner = page.getByRole("region", { name: "Analytics" });
    await expect(banner).toBeVisible();
    expect(hits, "before accept").toEqual([]);

    await banner.getByRole("button", { name: "Accept" }).click();
    await expect(banner).toHaveCount(0);
    await expect.poll(() => page.evaluate(() => localStorage.getItem("rio-analytics"))).toBe("accepted");
    const script = page.locator("script[data-rio-gtag]");
    await expect(script).toHaveAttribute("src", `https://www.googletagmanager.com/gtag/js?id=${E2E_GA_ID}`);
    await expect.poll(() => hits.some((url) => url.includes(`/gtag/js?id=${E2E_GA_ID}`))).toBe(true);
    expect(hits.every((url) => url.includes("googletagmanager.com"))).toBe(true);
  });
});

test("a stored decline loads no Google tag", async ({ page }) => {
  const hits = watchGoogle(page);
  await page.route(GOOGLE, (route) => route.abort());
  await page.goto("/privacy");
  await expect(page.getByRole("heading", { name: "Privacy policy" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Analytics" })).toHaveCount(0);
  await expect.poll(() => page.evaluate(() => localStorage.getItem("rio-analytics"))).toBe("declined");
  expect(hits).toEqual([]);
  expect(await page.locator('script[data-rio-gtag]').count()).toBe(0);
});
