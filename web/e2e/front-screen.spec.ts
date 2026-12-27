import { mkdirSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

function channel(value: number): number {
  const s = value / 255;
  return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
}

function luminance(color: string): number {
  const match = color.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
  if (!match) return 0;
  const r = channel(Number(match[1]));
  const g = channel(Number(match[2]));
  const b = channel(Number(match[3]));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function ratio(fg: string, bg: string): number {
  const a = luminance(fg);
  const b = luminance(bg);
  const [hi, lo] = a > b ? [a, b] : [b, a];
  return (hi + 0.05) / (lo + 0.05);
}

async function contrast(page: Page, selector: string, backgroundSelector?: string) {
  return page.evaluate(
    ({ selector, backgroundSelector }) => {
      const node = document.querySelector(selector);
      if (!node) return null;
      const style = getComputedStyle(node);
      const backdrop = backgroundSelector ? document.querySelector(backgroundSelector) : node;
      const back = backdrop ? getComputedStyle(backdrop).backgroundColor : style.backgroundColor;
      return { fg: style.color, bg: back, border: style.borderTopColor };
    },
    { selector, backgroundSelector },
  );
}

test("the old-host banner keeps the space and stays off preview aliases", async ({ page }) => {
  await page.setExtraHTTPHeaders({ "x-forwarded-host": "rio-rio-44fa.vercel.app" });
  await page.goto("/");
  const banner = page.locator(".rio-old-home");
  await expect(banner).toBeVisible();
  await expect(banner).toContainText("RIO now lives at riorunning.com");
  const gap = await banner.evaluate((node) => {
    const link = node.querySelector("a");
    const previous = link?.previousSibling;
    return previous?.textContent ?? "";
  });
  expect(gap.endsWith(" ") || gap.endsWith("\u00A0")).toBe(true);
  const paint = await banner.evaluate((node) => getComputedStyle(node).backgroundColor);
  expect(paint.replace(/\s/g, "")).toBe("rgb(18,17,16)");

  await page.setExtraHTTPHeaders({
    "x-forwarded-host": "rio-git-cursor-uiux-enhancement-v4-c72e-rio-44fa.vercel.app",
  });
  await page.goto("/");
  await expect(page.locator(".rio-old-home")).toHaveCount(0);
});

async function expectHeroCentered(page: Page) {
  const hero = await page.locator(".rio-hero").boundingBox();
  const mark = await page.locator(".rio-hero-mark").boundingBox();
  const cta = await page.locator(".rio-hero-cta").boundingBox();
  expect(hero && mark && cta).toBeTruthy();
  const heroCenter = hero!.x + hero!.width / 2;
  expect(Math.abs(mark!.x + mark!.width / 2 - heroCenter)).toBeLessThanOrEqual(4);
  expect(Math.abs(cta!.x + cta!.width / 2 - heroCenter)).toBeLessThanOrEqual(4);
}

test("desktop and tablet hero keep RIO and Get started centered", async ({ page }) => {
  for (const width of [1280, 1440, 1024, 768]) {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await expectHeroCentered(page);
    await page.evaluate(() => window.scrollTo(0, Math.round(window.innerHeight * 0.35)));
    await expectHeroCentered(page);
  }

  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const width of [1280, 768]) {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await expectHeroCentered(page);
  }
});

test("the landing fits a 1280x800 screen and links to About and Log in", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/");
  await page.evaluate(() => document.fonts.ready);
  await expect(page.getByRole("heading", { name: /Your race/ })).toBeVisible();
  await expect(page.getByRole("link", { name: "Log in" })).toHaveAttribute("href", "/sign-in?skip=1");
  await expect(page.locator("header.rio-public-top").getByRole("link", { name: "About" })).toHaveAttribute("href", "/about");
  await expect(page.getByText("Photo by Giant Asparagus on Pexels")).toHaveCount(0);
  await expect(page.locator(".rio-splash").getByText(/Not medical advice/)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Get started" })).toBeVisible();
  await expect(page.getByText("Free while in beta.").first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Built for the 800" })).toBeAttached();
  await expect(page.getByText("Your race,")).toBeVisible();
  await expect(page.getByText("your plan", { exact: true })).toBeVisible();
  await expect(page.getByText("result", { exact: true })).toBeVisible();

  await page.setViewportSize({ width: 375, height: 812 });
  const position = await page.locator(".rio-splash-photo").evaluate((node) => getComputedStyle(node).objectPosition);
  expect(position.startsWith("62%")).toBe(true);
  await expect(page.getByRole("button", { name: "Get started" })).toBeVisible();

  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/sign-in?skip=1");
  await expect(page.locator(".auth-screen").getByText(/Not medical advice/)).toBeVisible();
});

test("landing footer shots", async ({ browser }) => {
  const dir = process.env.RIO_ARTIFACTS;
  test.skip(!dir, "screenshots are saved only when RIO_ARTIFACTS is set");
  mkdirSync(dir!, { recursive: true });
  for (const theme of ["light", "dark"] as const) {
    for (const width of [1280, 768, 375]) {
      const page = await browser.newPage({ viewport: { width, height: width === 375 ? 812 : 800 } });
      await page.addInitScript((value) => localStorage.setItem("rio-theme", value), theme);
      await page.goto("/");
      await page.getByRole("heading", { name: /Your race/ }).waitFor();
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({ path: `${dir}/landing-${width}-${theme}.png` });
      if (width === 1280 && theme === "light") {
        await page.goto("/sign-in?skip=1");
        await page.screenshot({ path: `${dir}/signin-1280-light.png` });
      }
      await page.close();
    }
  }
});

test("auth credit and input borders meet contrast in light and dark", async ({ page }) => {
  for (const theme of ["light", "dark"] as const) {
    await page.addInitScript((value) => localStorage.setItem("rio-theme", value), theme);
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto("/sign-in?skip=1");
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    const credit = await contrast(page, ".auth-screen .rio-photo-credit");
    expect(credit).not.toBeNull();
    expect(ratio(credit!.fg, credit!.bg)).toBeGreaterThanOrEqual(4.5);
    const field = await contrast(page, ".rio-auth-card input", ".rio-auth-card");
    expect(field).not.toBeNull();
    expect(ratio(field!.border, field!.bg)).toBeGreaterThanOrEqual(3);
    if (!page.url().includes("google")) {
      const subtitle = page.locator(".rio-auth-hero .rio-range");
      if ((await subtitle.count()) > 0) {
        const text = await subtitle.innerText();
        const google = await page.getByRole("button", { name: "Continue with Google" }).count();
        if (google === 0) expect(text).toBe("Use your email and password.");
        else expect(text).toContain("Use Google");
      }
    }
  }
});
