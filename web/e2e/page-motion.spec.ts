import { expect, test } from "@playwright/test";

test("page transitions use the View Transitions API and stay under the ceiling", async ({ page }) => {
  await page.addInitScript(() => {
    const start = document.startViewTransition?.bind(document);
    if (!start) return;
    document.startViewTransition = (callback) => {
      const count = Number(document.documentElement.dataset.rioVtCount || "0") + 1;
      document.documentElement.dataset.rioVtCount = String(count);
      return start(callback);
    };
  });
  await page.goto("/privacy");
  const tokens = await page.evaluate(() => {
    const style = getComputedStyle(document.documentElement);
    return {
      page: style.getPropertyValue("--rio-dur-page").trim(),
      spring: style.getPropertyValue("--rio-ease-spring").trim(),
      rise: style.getPropertyValue("--rio-rise-sm").trim(),
      press: style.getPropertyValue("--rio-scale-pop").trim(),
    };
  });
  const pageMs = tokens.page.endsWith("ms") ? Number.parseFloat(tokens.page) : Number.parseFloat(tokens.page) * 1000;
  expect(pageMs).toBe(250);
  expect(tokens.spring).toContain("cubic-bezier");
  expect(tokens.rise).toBe("4px");
  expect(Number.parseFloat(tokens.press)).toBeCloseTo(0.96);
  await expect(page.getByRole("heading", { level: 1, name: "Privacy policy" })).toBeVisible();

  await page.locator(".rio-legal-switch").getByRole("link", { name: "Terms" }).click();
  await expect(page).toHaveURL(/\/terms$/);
  await expect(page.getByRole("heading", { level: 1, name: "Terms" })).toBeVisible();
  await expect.poll(() => page.evaluate(() => document.documentElement.dataset.rioVtCount)).toBe("1");
  await expect(page.getByRole("heading", { level: 1, name: "Privacy policy" })).toBeHidden();
  const opacity = await page.getByRole("heading", { level: 1, name: "Terms" }).evaluate((el) => getComputedStyle(el).opacity);
  expect(Number(opacity)).toBeGreaterThan(0.9);
});

test("a primary button stays put on hover and scales on press", async ({ page }) => {
  await page.goto("/sign-in");
  const button = page.getByRole("button", { name: "Log in" });
  const before = await button.boundingBox();
  await button.hover();
  await expect.poll(async () => button.evaluate((el) => getComputedStyle(el).transform)).toMatch(/^none$|^matrix\(1, 0, 0, 1, 0, 0\)$/);
  const after = await button.boundingBox();
  expect(before && after).toBeTruthy();
  expect(Math.abs((after?.y || 0) - (before?.y || 0))).toBeLessThan(0.5);
  expect(Math.abs((after?.height || 0) - (before?.height || 0))).toBeLessThan(0.5);
  await page.mouse.down();
  await expect.poll(async () => button.evaluate((el) => getComputedStyle(el).transform)).toBe("matrix(0.96, 0, 0, 0.96, 0, 0)");
  await page.mouse.up();
});

test("reduced motion leaves the button and the page transition unmoved", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/sign-in");
  const button = page.getByRole("button", { name: "Log in" });
  await button.hover();
  await page.waitForTimeout(200);
  const transform = await button.evaluate((el) => getComputedStyle(el).transform);
  expect(transform === "none" || transform === "matrix(1, 0, 0, 1, 0, 0)").toBeTruthy();
  await page.goto("/privacy");
  await page.locator(".rio-legal-switch").getByRole("link", { name: "Terms" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Terms" })).toBeVisible();
  const shell = page.locator(".rio-page-motion").filter({ has: page.getByRole("heading", { level: 1, name: "Terms" }) });
  await expect(shell).not.toHaveClass(/is-fallback/);
});

test("splash S1-S5 enters once, a new tab enters again, and the photo stays put", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/");
  const splash = page.locator(".rio-splash");
  await expect(splash).toHaveClass(/is-entering/);
  await expect(page.getByRole("heading", { name: "Your Race, Your Plan, Your Result" })).toBeVisible();
  await page.mouse.move(20, 40);
  await page.mouse.move(300, 500);
  const position = await splash.evaluate((node) => getComputedStyle(node).backgroundPosition);
  expect(position.startsWith("92%")).toBe(true);

  await page.reload();
  await expect(page.locator(".rio-splash")).not.toHaveClass(/is-entering/);
  await expect(page.getByRole("heading", { name: "Your Race, Your Plan, Your Result" })).toBeVisible();

  const again = await page.context().newPage();
  await again.setViewportSize({ width: 375, height: 812 });
  await again.goto("/");
  await expect(again.locator(".rio-splash")).toHaveClass(/is-entering/);
  await again.close();
});

test("reduced motion keeps the splash still", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  const splash = page.locator(".rio-splash");
  await expect(splash).toHaveClass(/is-quiet/);
  await expect(splash).not.toHaveClass(/is-entering/);
  const heading = page.getByRole("heading", { name: "Your Race, Your Plan, Your Result" });
  await expect(heading).toBeVisible();
  const motion = await heading.evaluate((el) => {
    const style = getComputedStyle(el);
    return { transform: style.transform, name: style.animationName };
  });
  expect(motion.name).toBe("none");
  expect(motion.transform === "none" || motion.transform === "matrix(1, 0, 0, 1, 0, 0)").toBeTruthy();
});
