import { expect, test, type Page } from "@playwright/test";

const ACCENT = "rgb(226, 90, 50)";

async function tabTo(page: Page, selector: string) {
  for (let i = 0; i < 24; i += 1) {
    const hit = await page.evaluate((sel) => document.activeElement?.matches(sel) ?? false, selector);
    if (hit) return;
    await page.keyboard.press("Tab");
  }
  throw new Error(`Tab never reached ${selector}`);
}

async function ring(page: Page) {
  return page.evaluate(() => {
    const active = document.activeElement;
    if (!active || active === document.body) return null;
    const style = getComputedStyle(active);
    const rings = [...document.querySelectorAll("body *")].filter((el) => {
      const paint = getComputedStyle(el);
      return paint.outlineStyle === "solid" && parseFloat(paint.outlineWidth) > 0;
    });
    return {
      width: style.outlineWidth,
      style: style.outlineStyle,
      offset: style.outlineOffset,
      color: style.outlineColor,
      count: rings.length,
    };
  });
}

test("primary and secondary share one hover and do not move", async ({ page }) => {
  await page.goto("/sign-in");
  const login = page.getByRole("button", { name: "Log in" });
  const create = page.getByRole("link", { name: "Create account" });
  await expect(login).toBeVisible();
  await expect(create).toBeVisible();
  const loginBox = await login.boundingBox();
  const createBox = await create.boundingBox();
  const loginRest = await login.evaluate((el) => getComputedStyle(el).backgroundColor);
  const createRest = await create.evaluate((el) => getComputedStyle(el).backgroundColor);
  await login.hover();
  await expect.poll(async () => login.evaluate((el) => getComputedStyle(el).backgroundColor)).not.toBe(loginRest);
  const loginHover = await login.boundingBox();
  expect(Math.abs((loginHover?.y || 0) - (loginBox?.y || 0))).toBeLessThan(0.5);
  expect(Math.abs((loginHover?.height || 0) - (loginBox?.height || 0))).toBeLessThan(0.5);
  await create.hover();
  await expect.poll(async () => create.evaluate((el) => getComputedStyle(el).backgroundColor)).not.toBe(createRest);
  const createHover = await create.boundingBox();
  expect(Math.abs((createHover?.y || 0) - (createBox?.y || 0))).toBeLessThan(0.5);
  expect(Math.abs((createHover?.height || 0) - (createBox?.height || 0))).toBeLessThan(0.5);
  await expect.poll(async () => login.evaluate((el) => getComputedStyle(el).backgroundColor)).toBe(loginRest);
});

test("a text link does not take the shared lift", async ({ page }) => {
  await page.goto("/privacy");
  const link = page.locator(".rio-legal-switch a");
  await expect(link).toBeVisible();
  await link.hover();
  await page.waitForTimeout(250);
  const transform = await link.evaluate((el) => getComputedStyle(el).transform);
  expect(transform === "none" || transform === "matrix(1, 0, 0, 1, 0, 0)").toBeTruthy();
});

test("keyboard focus draws one accent ring", async ({ page }) => {
  await page.goto("/sign-in");
  await expect(page.getByRole("button", { name: "Log in" })).toBeVisible();
  await tabTo(page, "#email");
  const email = await ring(page);
  expect(email).toMatchObject({ width: "2px", style: "solid", offset: "3px", color: ACCENT, count: 1 });
  const card = await page.locator(".rio-auth-card").evaluate((el) => getComputedStyle(el).outlineStyle);
  expect(card).not.toBe("solid");

  await page.goto("/about");
  await expect(page.locator(".rio-public-top .rio-brand")).toBeVisible();
  await tabTo(page, ".rio-public-top .rio-brand");
  const brand = await ring(page);
  expect(brand).toMatchObject({ width: "2px", style: "solid", offset: "3px", color: ACCENT, count: 1 });
});

test("reduced motion leaves the shared hover unmoved", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/sign-in");
  const create = page.getByRole("link", { name: "Create account" });
  await expect(create).toBeVisible();
  await create.hover();
  await page.waitForTimeout(200);
  const transform = await create.evaluate((el) => getComputedStyle(el).transform);
  expect(transform === "none" || transform === "matrix(1, 0, 0, 1, 0, 0)").toBeTruthy();
});
