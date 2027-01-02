import { expect, test, type Page, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-11-10",
  next_session: "2026-11-10",
  prefs: {
    timezone: "America/Los_Angeles",
    pace_units: "mi",
    units: "miles",
    no_watch: false,
    easy_pace: "7:25",
    easy_pace_unit: "mi",
    intro_seen: true,
    date_format: "short",
    start_date: "today",
    confirm_adapt: false,
    show_ids: false,
    compact: false,
    preferred: "",
  },
};

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page) {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/me" || path === "/auth/session") return json(route, athlete);
    if (path === "/auth/google") return json(route, { detail: "Accounts are not available." }, 503);
    if (path === "/seasons/current") return json(route, null);
    return json(route, { detail: "Not mocked." }, 404);
  });
}

async function box(page: Page, selector: string) {
  return page.locator(selector).evaluate((element) => {
    const rect = element.getBoundingClientRect();
    const style = getComputedStyle(element);
    return {
      top: rect.top,
      bottom: rect.bottom,
      height: rect.height,
      transform: style.transform,
      transitionProperty: style.transitionProperty,
      position: style.position,
    };
  });
}

test("H1-H3 and H6: a phone hides the header on the way down, shows it on the way up, and keeps the bottom bar", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await install(page);
  await page.goto("/library");
  await expect(page.getByRole("navigation", { name: "Pages" }).getByRole("link", { name: "More" })).toBeVisible();
  await expect(page.locator(".rio-links")).toHaveCSS("position", "fixed");
  const before = await box(page, ".rio-nav-top");
  expect(before.top).toBeGreaterThanOrEqual(0);
  expect(before.top).toBeLessThan(8);

  await page.evaluate(() => window.scrollTo(0, 40));
  await expect(page.locator(".rio-nav")).not.toHaveClass(/is-away/);

  await page.evaluate(() => window.scrollTo(0, 700));
  await expect(page.locator(".rio-nav")).toHaveClass(/is-away/);
  await expect.poll(async () => (await box(page, ".rio-nav-top")).bottom).toBeLessThanOrEqual(1);
  const hidden = await box(page, ".rio-nav-top");
  expect(hidden.transform).not.toBe("none");

  const links = await box(page, ".rio-links");
  const sub = await box(page, ".rio-subnav");
  expect(links.position).toBe("fixed");
  expect(links.bottom).toBeGreaterThan(844 - 2);
  expect(links.top).toBeGreaterThan(844 - 90);
  expect(sub.position).not.toBe("fixed");
  expect(sub.bottom).toBeLessThan(links.top);

  await page.evaluate(() => window.scrollTo(0, 280));
  await expect(page.locator(".rio-nav")).not.toHaveClass(/is-away/);
  await expect.poll(async () => (await box(page, ".rio-nav-top")).top).toBeGreaterThanOrEqual(0);
  const shown = await box(page, ".rio-nav-top");
  expect(shown.bottom).toBeGreaterThan(40);

  await page.getByRole("navigation", { name: "Pages" }).getByRole("link", { name: "More" }).click();
  await expect(page.getByRole("heading", { name: "More" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Log out" })).toBeVisible();
});

test("H4: a wide screen keeps the header visible while the page moves", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await install(page);
  await page.goto("/guide");
  await expect(page.getByRole("link", { name: "Home" })).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 900));
  await expect(page.locator(".rio-nav")).not.toHaveClass(/is-away/);
  await expect.poll(async () => (await box(page, ".rio-nav-top")).bottom).toBeGreaterThan(40);
  const top = await box(page, ".rio-nav-top");
  expect(top.top).toBeGreaterThanOrEqual(0);
  expect(top.bottom).toBeGreaterThan(40);
  expect(top.transform).toBe("none");
  await expect(page.locator("#rio-account-menu .rio-account-link")).toHaveCount(0);
  await expect(page.locator("#rio-account-menu .rio-account-link").first()).toBeHidden();
  await expect(page.getByRole("link", { name: "Start session" })).toBeVisible();
});

test("H5: reduced motion still hides the phone header without a transform transition", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 390, height: 844 });
  await install(page);
  await page.goto("/guide");
  await expect(page.getByRole("navigation", { name: "Pages" }).getByRole("link", { name: "More" })).toBeVisible();
  await expect(page.locator(".rio-links")).toHaveCSS("position", "fixed");
  await expect(page.getByRole("heading", { name: "How to use RIO" })).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 700));
  await expect(page.locator(".rio-nav")).toHaveClass(/is-away/);
  await expect.poll(async () => (await box(page, ".rio-nav-top")).bottom).toBeLessThanOrEqual(1);
  const hidden = await box(page, ".rio-nav-top");
  expect(hidden.transitionProperty).toBe("none");
  const links = await box(page, ".rio-links");
  expect(links.bottom).toBeGreaterThan(844 - 2);
});
