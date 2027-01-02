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

const PATHS = ["/library", "/stretch", "/recovery", "/core", "/foam", "/settings", "/more", "/profile"] as const;
const TABS = ["Home", "Plan", "Activity", "Library", "More"] as const;

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function signedIn(page: Page) {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/me" || path === "/auth/session") return json(route, athlete);
    if (path === "/seasons/current") return json(route, null);
    if (path === "/settings") return json(route, athlete);
    return json(route, { detail: "Not mocked." }, 404);
  });
}

async function shell(page: Page) {
  return page.evaluate(() => {
    const links = document.querySelector(".rio-links");
    const sub = document.querySelector(".rio-subnav");
    const tabs = [...(links?.querySelectorAll(":scope > a") ?? [])]
      .filter((node) => getComputedStyle(node).display !== "none")
      .map((node) => (node.textContent || "").trim());
    const active = [...(links?.querySelectorAll(":scope > a.is-active") ?? [])].map((node) => (node.textContent || "").trim());
    const pills = [...(sub?.querySelectorAll("a") ?? [])].map((node) => {
      const box = node.getBoundingClientRect();
      return {
        label: (node.textContent || "").trim(),
        width: box.width,
        scrollWidth: node.scrollWidth,
        current: node.getAttribute("aria-current"),
      };
    });
    const pinned = [...document.querySelectorAll("body *")].filter((node) => {
      const style = getComputedStyle(node);
      if (style.position !== "fixed") return false;
      const box = node.getBoundingClientRect();
      return box.height > 24 && box.bottom >= window.innerHeight - 2 && box.width >= window.innerWidth - 2;
    }).length;
    return {
      tabs,
      active,
      pills,
      pinned,
      subPosition: sub ? getComputedStyle(sub).position : "",
      subOverflow: sub ? getComputedStyle(sub).overflowX : "",
      subScrollbar: sub ? getComputedStyle(sub).scrollbarWidth : "",
    };
  });
}

test("UX-01 phone pages keep one bottom bar, five tabs, and full sub-nav labels", async ({ page }) => {
  await signedIn(page);
  await page.setViewportSize({ width: 375, height: 812 });
  for (const path of PATHS) {
    await page.goto(path);
    await expect(page.getByRole("button", { name: "Menu" })).toHaveCount(0);
    await expect(page.locator(".rio-links")).toBeVisible();
    await expect(page.locator(".rio-links")).toHaveCSS("position", "fixed");
    await expect.poll(async () => (await shell(page)).tabs).toEqual([...TABS]);
    const view = await shell(page);
    expect(view.tabs, path).toEqual([...TABS]);
    expect(view.active, path).toHaveLength(1);
    expect(view.pinned, path).toBe(1);
    if (view.pills.length) {
      expect(view.subPosition, path).toBe("relative");
      expect(["visible", "auto"]).toContain(view.subOverflow);
      expect(view.subScrollbar, path).toBe("none");
      for (const pill of view.pills) {
        expect(pill.label.length, path).toBeGreaterThan(0);
        expect(pill.label.includes("…"), `${path} ${pill.label}`).toBe(false);
        expect(pill.scrollWidth, `${path} ${pill.label}`).toBeLessThanOrEqual(Math.ceil(pill.width) + 1);
      }
    }
  }
});

test("UX-01 /settings marks More once and hides the section-index scrollbar", async ({ page }) => {
  await signedIn(page);
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Pages" }).getByRole("link", { name: "More" })).toHaveAttribute("aria-current", "page");
  await expect(page.locator(".rio-links > a.is-active")).toHaveCount(1);
  await expect(page.locator(".rio-links > a.is-active")).toHaveText("More");
  const index = page.locator(".rio-settings-index");
  await expect(index).toBeVisible();
  await expect(index.locator("[aria-current='true']")).toHaveCount(1);
  const bar = await index.evaluate((node) => ({
    overflow: getComputedStyle(node).overflowX,
    scrollbar: getComputedStyle(node).scrollbarWidth,
    webkit: getComputedStyle(node, "::-webkit-scrollbar").display,
  }));
  expect(["visible", "auto"]).toContain(bar.overflow);
  expect(bar.scrollbar).toBe("none");
});

test("UX-01 /plan phase strip hides the native scrollbar and stays scrollable", async ({ page }) => {
  const email = `ux01-${Date.now()}@example.com`;
  const created = await page.request.post("http://localhost:8000/auth/sign-up", {
    data: { email, password: "correct-horse", name: "Ada" },
  });
  expect(created.ok()).toBeTruthy();
  await page.goto("/sign-in?skip=1");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByRole("button", { name: "Log in", exact: true }).click({ force: true });
  await expect(page).not.toHaveURL(/\/sign-in/);
  const pace = await page.request.patch("http://localhost:8000/settings", {
    data: { easy_pace: "7:25", easy_pace_unit: "mi", intro_seen: true },
  });
  expect(pace.ok()).toBeTruthy();
  const season = await page.request.post("http://localhost:8000/seasons", {
    data: {
      current_time: "2:05.0",
      start_date: "2026-11-08",
      goal_time: "1:58.0",
      goal_date: "2027-07-08",
    },
  });
  expect(season.ok()).toBeTruthy();
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/plan");
  await page.getByRole("tab", { name: "Phases" }).click();
  await expect(page.getByRole("group", { name: "Season phases" })).toBeVisible();
  const phase = page.locator(".rio-phase-bar");
  await expect(phase).toBeVisible();
  const bar = await phase.evaluate((node) => ({
    overflow: getComputedStyle(node).overflowX,
    scrollbar: getComputedStyle(node).scrollbarWidth,
  }));
  expect(["auto", "scroll"]).toContain(bar.overflow);
  expect(bar.scrollbar).toBe("none");
});

test("UX-01 sub-nav pills stay reachable by keyboard", async ({ page }) => {
  await signedIn(page);
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/library");
  const foam = page.getByRole("navigation", { name: "Library" }).getByRole("link", { name: "Foam rolling" });
  await foam.focus();
  await expect(foam).toBeFocused();
  await expect(page.getByRole("navigation", { name: "Library" }).getByRole("link", { name: "Library" })).toHaveAttribute(
    "aria-current",
    "page",
  );
});
