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
    return json(route, { detail: "Not mocked." }, 404);
  });
}

async function signedOut(page: Page) {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    if (url.pathname === "/auth/session") return json(route, { signed_in: false });
    return json(route, { detail: "Not mocked." }, 404);
  });
}

test("SV1 the landing eyebrow is 16px white and the desktop CTA sits in the top corner", async ({ page }) => {
  await signedOut(page);
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/");
  const eyebrow = page.locator(".rio-brand-owned");
  await expect(eyebrow).toHaveText("Runner Intelligence Owned");
  await expect(eyebrow).toHaveCSS("font-size", "16px");
  await expect(eyebrow).toHaveCSS("color", "rgb(255, 255, 255)");
  const strip = await page.locator(".rio-splash-strip").evaluate((node) => getComputedStyle(node).backgroundColor);
  expect(strip.replace(/\s/g, "")).toBe("rgba(18,17,16,0.92)");

  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Get started" })).toBeVisible();
  await expect(page.getByText("Free while in beta.").first()).toBeVisible();
  const order = await page.locator(".rio-splash-copy").evaluate((node) => {
    const support = node.querySelector(".rio-splash-support");
    const button = node.querySelector(".rio-splash-go");
    if (!support || !button) return false;
    return Boolean(support.compareDocumentPosition(button) & Node.DOCUMENT_POSITION_FOLLOWING);
  });
  expect(order).toBe(true);
  const button = await page.locator(".rio-splash-go").boundingBox();
  expect(button?.height).toBeGreaterThanOrEqual(48);
});

test("SV2 the phone sub-nav sits in page flow above one bottom bar", async ({ page }) => {
  await signedIn(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/library");
  await expect(page.getByRole("button", { name: "Menu" })).toBeVisible();
  const seam = await page.evaluate(() => {
    const links = document.querySelector(".rio-links");
    const sub = document.querySelector(".rio-subnav");
    const linksBox = links?.getBoundingClientRect();
    const subBox = sub?.getBoundingClientRect();
    return {
      subPosition: sub ? getComputedStyle(sub).position : "",
      linksPosition: links ? getComputedStyle(links).position : "",
      subBottom: subBox?.bottom ?? 0,
      linksTop: linksBox?.top ?? 0,
      linksBottom: linksBox?.bottom ?? 0,
    };
  });
  expect(seam.subPosition).toBe("relative");
  expect(seam.linksPosition).toBe("fixed");
  expect(seam.subBottom).toBeLessThan(seam.linksTop);
  expect(seam.linksBottom).toBeGreaterThan(844 - 2);
});

test("SV3 the account menu lists Settings, Profile, Start session, and Log out", async ({ page }) => {
  await signedIn(page);
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/guide");
  await expect(page.getByRole("link", { name: "Start session" })).toBeVisible();
  await expect(page.locator("#rio-account-menu .rio-account-link").first()).toBeHidden();
  await page.getByRole("button", { name: "Account" }).click();
  const menu = page.locator("#rio-account-menu");
  await expect(menu).toBeVisible();
  const names = await menu.locator("a, button").evaluateAll((nodes) =>
    nodes.filter((node) => getComputedStyle(node).display !== "none").map((node) => (node.textContent || "").trim()),
  );
  expect(names).toEqual(["Settings", "Profile", "Guide"]);

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/guide");
  await page.getByRole("button", { name: "Menu" }).click();
  const phone = await page.locator("#rio-account-menu").locator("a, button").evaluateAll((nodes) => nodes.map((node) => (node.textContent || "").trim()));
  expect(phone).toEqual(["Settings", "Profile", "Guide", "Start session", "Log out"]);
});

test("SV4 auth screens share one card width and the fields fill it", async ({ page }) => {
  await signedOut(page);
  await page.setViewportSize({ width: 1280, height: 800 });
  const widths: number[] = [];
  for (const path of ["/sign-in?skip=1", "/create-account"]) {
    await page.goto(path);
    await expect(page.locator(".rio-auth-card")).toBeVisible();
    const size = await page.locator(".rio-auth-card").evaluate((node) => {
      const card = node.getBoundingClientRect().width;
      const title = node.querySelector("h1");
      const titleBox = title?.getBoundingClientRect();
      const field = node.querySelector("input")?.getBoundingClientRect().width ?? 0;
      const button = node.querySelector(".rio-primary")?.getBoundingClientRect().width ?? 0;
      return {
        card,
        titleWidth: titleBox?.width ?? 0,
        titleRight: (titleBox?.right ?? 0) - node.getBoundingClientRect().left,
        field,
        button,
      };
    });
    expect(size.titleRight).toBeLessThanOrEqual(size.card);
    expect(Math.abs(size.field - size.button)).toBeLessThanOrEqual(1);
    widths.push(Math.round(size.card));
  }
  expect(widths[0]).toBe(widths[1]);
  expect(widths[0]).toBeLessThanOrEqual(448);
});
