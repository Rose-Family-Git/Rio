import { expect, test } from "@playwright/test";
import { monthsLater } from "../lib/start-form";
import { saveMeasuredHeartRate } from "./pass-heart-rate";

const PAGES = ["/", "/tools/800", "/for-coaches"] as const;

async function noSideScroll(page: import("@playwright/test").Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
}

test("signed-out nav is complete at 1280px and compact at 375px", async ({ page }) => {
  for (const path of PAGES) {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto(path);
    const header = page.locator("header.rio-public-top");
    await expect(header.getByRole("link", { name: "800m Splits" })).toBeVisible();
    await expect(header.getByRole("link", { name: "For Coaches" })).toBeVisible();
    await expect(header.getByRole("link", { name: "About" })).toBeVisible();
    await expect(header.getByRole("link", { name: "Log in" })).toBeVisible();
    await expect(header.getByRole("link", { name: "Get started" })).toHaveCount(0);
    await expect(header.getByRole("link", { name: "Reviews" })).toHaveCount(0);
    if (path === "/") {
      await expect(header.getByRole("link", { name: "RIO", exact: true })).toHaveCount(0);
      await expect(page.getByRole("link", { name: "RIO", exact: true })).toBeVisible();
    } else {
      await expect(header.getByRole("link", { name: "RIO", exact: true })).toBeVisible();
    }

    await page.setViewportSize({ width: 375, height: 812 });
    await page.goto(path);
    const menu = page.getByRole("button", { name: "Menu" });
    await expect(menu).toBeVisible();
    await menu.click();
    await expect(page.getByRole("link", { name: "800m Splits" }).first()).toBeVisible();
    await expect(page.getByRole("link", { name: "For Coaches" }).first()).toBeVisible();
    await expect(page.getByRole("link", { name: "About" }).first()).toBeVisible();
    await expect(page.getByRole("link", { name: "Log in" }).first()).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(menu).toHaveAttribute("aria-expanded", "false");
    await noSideScroll(page);
  }
});

test("nav links land on the named pages", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/");
  await page.locator("header.rio-public-top").getByRole("link", { name: "800m Splits" }).click();
  await expect(page).toHaveURL(/\/tools\/800$/);
  await page.locator("header.rio-public-top").getByRole("link", { name: "For Coaches" }).click();
  await expect(page).toHaveURL(/\/for-coaches$/);
  await page.locator("header.rio-public-top").getByRole("link", { name: "About" }).click();
  await expect(page).toHaveURL(/\/about$/);
  await page.goto("/tools/800");
  await page.locator("header.rio-public-top").getByRole("link", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/sign-in$/);
  await page.goto("/");
  await page.getByRole("button", { name: "Get started" }).click();
  await expect(page).toHaveURL(/\/sign-in\?skip=1$/);
});

test("/800m-splits is a permanent redirect to the splits table", async ({ request }) => {
  const response = await request.get("/800m-splits", { maxRedirects: 0 });
  expect(response.status()).toBe(308);
  expect(response.headers().location).toMatch(/\/tools\/800\/?$/);
});

test("the homepage preview is a teaser and carries inputs in sessionStorage", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("[data-home-section]")).toHaveCount(4);
  await expect(page.getByRole("heading", { name: "Built for the 800" })).toBeVisible();
  await expect(page.getByText("a reply is not promised")).toHaveCount(0);
  await expect(page.getByText("There is no live chat")).toHaveCount(0);
  const text = await page.locator("body").innerText();
  expect(text).not.toMatch(/Strava|probability|readiness|Free tools/i);
  expect(await page.locator('a[href="/reviews"]').count()).toBe(0);

  await page.waitForLoadState("networkidle");
  const requests: string[] = [];
  page.on("request", (req) => {
    const url = new URL(req.url());
    if (url.port === "8000") requests.push(`${req.method()} ${url.pathname}`);
  });

  const race = new Date();
  race.setDate(race.getDate() + 21);
  const raceDate = `${race.getFullYear()}-${String(race.getMonth() + 1).padStart(2, "0")}-${String(race.getDate()).padStart(2, "0")}`;

  await page.getByLabel("Current 800m").fill("2:02.9");
  await page.getByLabel("Goal 800m").fill("1:55.0");
  await page.getByLabel("Race date").fill(raceDate);
  await page.getByRole("button", { name: "Show my preview" }).click();
  await expect(page.getByRole("heading", { name: "Your goal splits" })).toBeVisible();
  await expect(page.getByText("You are aiming to drop 7.9 s.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Sample week 1" })).toBeVisible();
  await expect(page.getByText("Monday:")).toBeVisible();
  await expect(page.getByText("easy run").first()).toBeVisible();
  await expect(page.getByText("Sunday:")).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign up to build your full season" })).toBeVisible();
  expect(requests).toEqual([]);

  await page.getByLabel("Current 800m").fill("1:55.0");
  await page.getByLabel("Goal 800m").fill("1:58.0");
  await expect(page.getByText("Your goal is slower than your current time.")).toBeVisible();
  await page.getByLabel("Goal 800m").fill("1:55.0");
  await expect(page.getByText("Your goal matches your current time.")).toBeVisible();

  const today = `${new Date().getFullYear()}-${String(new Date().getMonth() + 1).padStart(2, "0")}-${String(new Date().getDate()).padStart(2, "0")}`;
  await page.getByLabel("Race date").fill(today);
  await expect(page.getByText("Pick a race date after today.")).toBeVisible();

  await page.getByLabel("Current 800m").fill("2:02.9");
  await page.getByLabel("Goal 800m").fill("1:55.0");
  await page.getByLabel("Race date").fill(raceDate);
  await page.getByRole("button", { name: "Show my preview" }).click();
  await page.getByRole("button", { name: "Sign up to build your full season" }).click();
  await expect(page).toHaveURL(/\/create-account$/);
  expect(page.url()).not.toContain("?");
  const stored = await page.evaluate(() => sessionStorage.getItem("rio-preview"));
  expect(stored).toContain("2:02.9");
  expect(stored).toContain("1:55.0");
  expect(stored).toContain(raceDate);
});

test("FAQ items open by tap", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/");
  const item = page.locator(".rio-home-faq details").first();
  await item.locator("summary").click();
  await expect(item).toHaveAttribute("open", "");
  await page.setViewportSize({ width: 1280, height: 800 });
  await item.locator("summary").click();
  await expect(item).not.toHaveAttribute("open", "");
});

test("/for-coaches is public, honest, and in the sitemap", async ({ page, request }) => {
  const response = await request.get("/for-coaches");
  expect(response.status()).toBe(200);
  const html = await response.text();
  expect(html).toContain("Rio for coaches");
  expect(html).toContain("Coach access is by request");
  expect(html).toContain("both 18 or older");
  expect(html).toContain('rel="canonical" href="https://www.riorunning.com/for-coaches"');
  expect(html).toMatch(/name="robots" content="index,\s*follow"/);
  expect(html).not.toMatch(/Strava|probability|readiness/i);

  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/for-coaches");
  await expect(page.getByRole("heading", { name: "Rio for coaches" })).toBeVisible();
  await expect(page.locator("header.rio-public-top")).toBeVisible();
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/for-coaches");
  await expect(page.getByRole("link", { name: "Create an account" })).toHaveAttribute("href", "/create-account");

  const map = await request.get("/sitemap.xml");
  expect(await map.text()).toContain("https://www.riorunning.com/for-coaches");
});

test("/tools/800 at 375px shows every column on the stacked cards", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/tools/800");
  await page.getByLabel("Goal 800m").fill("2:00.0");
  await expect(page.getByText("27.5")).toBeVisible();
  await expect(page.getByText("58.0")).toBeVisible();
  await expect(page.getByText("1:29.0")).toBeVisible();
  await expect(page.getByText("2:00.0").first()).toBeVisible();
  await expect(page.locator(".rio-tool-tile-label", { hasText: "200M" })).toBeVisible();
  await expect(page.locator(".rio-tool-tile-label", { hasText: "400M" })).toBeVisible();
  await expect(page.locator(".rio-tool-tile-label", { hasText: "600M" })).toBeVisible();
  await expect(page.locator(".rio-tool-tile-label", { hasText: "FINISH" })).toBeVisible();
  const plan = page.getByRole("link", { name: "Build a full 800m plan →" });
  await expect(plan).toBeVisible();
  const box = await plan.boundingBox();
  expect(box?.height).toBeGreaterThanOrEqual(44);
  await noSideScroll(page);
});

test("preview signup prefills Start in the same tab", async ({ page }) => {
  test.setTimeout(180_000);
  const email = `preview-${Date.now()}@example.com`;
  const race = monthsLater(
    `${new Date().getFullYear()}-${String(new Date().getMonth() + 1).padStart(2, "0")}-${String(new Date().getDate()).padStart(2, "0")}`,
    3,
  );
  await page.goto("/");
  await page.getByLabel("Current 800m").fill("2:02.9");
  await page.getByLabel("Goal 800m").fill("1:58.0");
  await page.getByLabel("Race date").fill(race);
  await page.getByRole("button", { name: "Show my preview" }).click();
  await page.getByRole("button", { name: "Sign up to build your full season" }).click();
  await expect(page).toHaveURL(/\/create-account$/);
  await expect(page.getByText("Saved on this machine.")).toBeVisible();
  await page.getByLabel("Name", { exact: true }).fill("Preview Runner");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByLabel("Username").fill(email.replace(/[^a-z0-9]/gi, "").slice(0, 20));
  await expect(page.getByLabel("Name", { exact: true })).toHaveValue("Preview Runner");
  await page.getByRole("checkbox", { name: /I agree to the/ }).check();
  await page.getByRole("button", { name: "Create account" }).click();
  await saveMeasuredHeartRate(page);
  await expect(page.getByRole("heading", { name: "Your easy pace" })).toBeVisible();
  await page.getByLabel("Easy pace").fill("7:45");
  await page.getByLabel("Usual long run").fill("8");
  await page.getByRole("button", { name: "Save easy pace" }).click();
  await expect(page.getByRole("heading", { name: "Start here" })).toBeVisible();
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page).toHaveURL(/\/start$/);
  await expect(page.getByLabel("Your 800 m time today")).toHaveValue("2:02.9");
  await expect(page.getByLabel("800 m time you're aiming for")).toHaveValue("1:58.0");
  await expect(page.getByLabel("Goal date")).toHaveValue(race);
  expect(await page.evaluate(() => sessionStorage.getItem("rio-preview"))).toBeNull();
});
