import { expect, test, type Page } from "@playwright/test";

const VIEWPORTS = [
  { width: 1440, height: 900 },
  { width: 1280, height: 800 },
  { width: 768, height: 1024 },
  { width: 390, height: 844 },
  { width: 360, height: 800 },
] as const;

const PUBLIC_PAGES = ["/", "/tools/800", "/for-coaches", "/about"] as const;

async function noSideScroll(page: Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(overflow).toBeLessThanOrEqual(1);
}

function channel(value: number): number {
  const s = value / 255;
  return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
}

function contrastRatio(fg: [number, number, number], bg: [number, number, number]): number {
  const lum = (rgb: [number, number, number]) =>
    0.2126 * channel(rgb[0]) + 0.7152 * channel(rgb[1]) + 0.0722 * channel(rgb[2]);
  const a = lum(fg);
  const b = lum(bg);
  const [hi, lo] = a > b ? [a, b] : [b, a];
  return (hi + 0.05) / (lo + 0.05);
}

function parseRgb(color: string): [number, number, number] {
  const match = color.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
  if (!match) return [0, 0, 0];
  return [Number(match[1]), Number(match[2]), Number(match[3])];
}

async function glyphBox(page: Page, selector: string) {
  return page.locator(selector).evaluate((node) => {
    const range = document.createRange();
    range.selectNodeContents(node);
    const rects = Array.from(range.getClientRects());
    if (rects.length === 0) return null;
    return {
      top: Math.min(...rects.map((rect) => rect.top)),
      bottom: Math.max(...rects.map((rect) => rect.bottom)),
      left: Math.min(...rects.map((rect) => rect.left)),
      right: Math.max(...rects.map((rect) => rect.right)),
    };
  });
}

test.describe("homepage front-page fixes", () => {
  for (const viewport of VIEWPORTS) {
    test(`no horizontal overflow at ${viewport.width}x${viewport.height}`, async ({ page }) => {
      await page.setViewportSize(viewport);
      for (const path of PUBLIC_PAGES) {
        await page.goto(path);
        await noSideScroll(page);
      }
    });

    test(`splits card defaults and edits at ${viewport.width}x${viewport.height}`, async ({ page }) => {
      await page.setViewportSize(viewport);
      await page.goto("/");
      const card = page.locator(".rio-idea2-splits");
      await expect(card).toBeVisible();
      const paint = await card.evaluate((node) => {
        const style = getComputedStyle(node);
        return { background: style.backgroundColor, border: style.borderTopWidth };
      });
      expect(paint.background).not.toBe("rgba(0, 0, 0, 0)");
      expect(paint.background).not.toBe("transparent");
      expect(Number.parseFloat(paint.border)).toBeGreaterThan(0);
      await expect(card.getByText("27.5", { exact: true })).toBeVisible();
      await expect(card.getByText("58.0", { exact: true })).toBeVisible();
      await expect(card.getByText("1:29.0", { exact: true })).toBeVisible();
      await expect(card.getByText("2:00.0", { exact: true })).toBeVisible();
      await page.locator("#home-splits-goal").fill("2:02.9");
      await expect(card.getByText("28.1", { exact: true })).toBeVisible();
      await expect(card.getByText("59.4", { exact: true })).toBeVisible();
      await expect(card.getByText("1:31.2", { exact: true })).toBeVisible();
      await expect(card.getByText("2:02.9", { exact: true })).toBeVisible();
      await page.locator("#home-splits-goal").fill("1:00.0");
      await expect(page.getByText("Enter an 800 time from 1:30.0 through 4:10.0, with tenths if you have them.")).toBeVisible();
      await expect(card.getByText("28.1", { exact: true })).toBeVisible();
      await expect(card.getByRole("link", { name: "800m Splits" })).toHaveAttribute("href", "/tools/800");
      await noSideScroll(page);
    });
  }

  test("sample week matches Rio's real week and keeps the caption", async ({ page }) => {
    await page.goto("/");
    const lines = await page.locator(".rio-sample-week li").allInnerTexts();
    expect(lines.map((line) => line.replace(/\s+/g, " ").trim())).toEqual([
      "Sunday: easy run",
      "Monday: easy run",
      "Tuesday: short reps",
      "Wednesday: easy run",
      "Thursday: short reps",
      "Friday: rest",
      "Saturday: long run",
    ]);
    await expect(page.getByText("A sample week. Your season is built from your own times.")).toBeVisible();
    await expect(page.getByText("longer reps")).toHaveCount(0);
    await expect(page.getByText("longer easy run")).toHaveCount(0);
    await expect(
      page.getByText(
        "The 800 is its own race. Rio plans it with track sessions in phases, with paces and race splits built from your own times, not a stretched distance plan.",
      ),
    ).toBeVisible();
  });

  test("sample week and splits cards stay wide at 768", async ({ page }) => {
    await page.setViewportSize({ width: 768, height: 1024 });
    await page.goto("/");
    const week = await page.locator(".rio-sample-week").boundingBox();
    const splits = await page.locator(".rio-idea2-splits").boundingBox();
    expect(week?.width ?? 0).toBeGreaterThanOrEqual(300);
    expect(splits?.width ?? 0).toBeGreaterThanOrEqual(300);
    const pad = await page.locator(".rio-home-track .rio-home-section").first().evaluate((node) => {
      const style = getComputedStyle(node);
      return { left: style.paddingLeft, right: style.paddingRight };
    });
    expect(pad.left).toBe("32px");
    expect(pad.right).toBe("32px");
  });

  test("desktop section padding stays 120px", async ({ page }) => {
    for (const width of [1280, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto("/");
      const pad = await page.locator(".rio-home-track .rio-home-section").first().evaluate((node) => {
        const style = getComputedStyle(node);
        return { left: style.paddingLeft, right: style.paddingRight };
      });
      expect(pad.left).toBe("120px");
      expect(pad.right).toBe("120px");
    }
  });

  test("preview is compact and live without Show my preview", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await expect(page.getByRole("button", { name: "Show my preview" })).toHaveCount(0);
    await expect(page.locator("#preview-goal")).toHaveAttribute("placeholder", "1:55.0");
    await expect(page.locator("#preview-current")).toHaveAttribute("placeholder", "2:02.9");
    const card = await page.locator(".rio-preview-card").boundingBox();
    expect(card?.height ?? 999).toBeLessThanOrEqual(420);
    const results = await page.locator(".rio-preview-results").boundingBox();
    expect(results?.height ?? 999).toBeLessThanOrEqual(16);
    const race = new Date();
    race.setDate(race.getDate() + 21);
    const raceDate = `${race.getFullYear()}-${String(race.getMonth() + 1).padStart(2, "0")}-${String(race.getDate()).padStart(2, "0")}`;
    await page.locator("#preview-current").fill("2:02.9");
    await page.locator("#preview-goal").fill("1:55.0");
    await page.locator("#preview-race").fill(raceDate);
    await expect(page.getByRole("heading", { name: "Your goal splits" })).toBeVisible();
    await expect(page.getByText("You are aiming to drop 7.9 s.")).toBeVisible();
    const today = `${new Date().getFullYear()}-${String(new Date().getMonth() + 1).padStart(2, "0")}-${String(new Date().getDate()).padStart(2, "0")}`;
    await page.locator("#preview-race").fill(today);
    await expect(page.getByText("Pick a race date after today.")).toBeVisible();
    await page.locator("#preview-current").fill("1:00");
    await expect(page.getByText("Enter an 800 time from 1:30.0 through 4:10.0, with tenths if you have them.")).toBeVisible();
  });

  test("Log in sits on the same row as the left nav", async ({ page }) => {
    for (const viewport of [
      { width: 1440, height: 900 },
      { width: 1280, height: 800 },
      { width: 768, height: 1024 },
    ]) {
      await page.setViewportSize(viewport);
      await page.goto("/");
      const login = await page.locator(".rio-public-top-login").boundingBox();
      const link = await page.locator(".rio-public-top-links a").first().boundingBox();
      expect(login && link).toBeTruthy();
      const loginCenter = login!.y + login!.height / 2;
      const linkCenter = link!.y + link!.height / 2;
      expect(Math.abs(loginCenter - linkCenter)).toBeLessThanOrEqual(2);
    }
  });

  test("hero CTA and scroll cue stay apart and on screen", async ({ page }) => {
    for (const viewport of VIEWPORTS) {
      await page.setViewportSize(viewport);
      await page.goto("/");
      await page.evaluate(() => window.scrollTo(0, 0));
      const cue = page.locator(".rio-hero-scroll");
      await expect(cue).toHaveText("SCROLL DOWN");
      await expect(page.getByText("TO START THE SEASON")).toHaveCount(0);
      const go = await page.locator(".rio-hero .rio-hero-go").boundingBox();
      const scroll = await cue.boundingBox();
      const cta = await page.locator(".rio-hero-cta").boundingBox();
      const copy = await page.locator(".rio-hero-scroll-copy").boundingBox();
      expect(go && scroll && cta && copy).toBeTruthy();
      const overlapX = Math.min(go!.x + go!.width, scroll!.x + scroll!.width) - Math.max(go!.x, scroll!.x);
      const overlapY = Math.min(go!.y + go!.height, scroll!.y + scroll!.height) - Math.max(go!.y, scroll!.y);
      expect(overlapX > 0 && overlapY > 0).toBe(false);
      if (overlapY > 0) {
        const gap = scroll!.x >= go!.x + go!.width ? scroll!.x - (go!.x + go!.width) : go!.x - (scroll!.x + scroll!.width);
        expect(gap).toBeGreaterThanOrEqual(16);
      }
      const height = viewport.height;
      expect(cta!.y + cta!.height).toBeLessThanOrEqual(height - 8);
      expect(copy!.y + copy!.height).toBeLessThanOrEqual(height - 8);
      if (viewport.width === 1440 && viewport.height === 900) {
        const hero = await page.locator(".rio-hero").boundingBox();
        expect(hero?.height ?? 999).toBeLessThanOrEqual(901);
      }
    }
  });

  test("mobile preview, trust, and FAQ cards are full width", async ({ page }) => {
    for (const viewport of [
      { width: 360, height: 800 },
      { width: 390, height: 844 },
    ]) {
      await page.setViewportSize(viewport);
      await page.goto("/");
      const min = viewport.width - 48;
      for (const selector of [
        ".rio-preview-card",
        ".rio-home-trust .rio-lower-card",
        '[data-home-section="faq"] .rio-lower-card',
      ]) {
        const box = await page.locator(selector).boundingBox();
        expect(box?.width ?? 0).toBeGreaterThanOrEqual(min);
      }
      const card = await page.locator(".rio-preview-card").boundingBox();
      expect(card).toBeTruthy();
      for (const input of await page.locator(".rio-preview input").all()) {
        const box = await input.boundingBox();
        expect(box).toBeTruthy();
        expect(box!.x).toBeGreaterThanOrEqual(card!.x - 1);
        expect(box!.x + box!.width).toBeLessThanOrEqual(card!.x + card!.width + 1);
      }
    }
  });

  test("mobile hero body stays inside the viewport", async ({ page }) => {
    for (const width of [320, 360, 390]) {
      await page.setViewportSize({ width, height: 800 });
      await page.goto("/");
      const rights = await page.locator(".rio-hero-body").evaluate((node) => {
        const range = document.createRange();
        range.selectNodeContents(node);
        return Array.from(range.getClientRects()).map((rect) => rect.right);
      });
      for (const right of rights) expect(right).toBeLessThanOrEqual(width);
      const built = await page.locator(".rio-hero-built").boundingBox();
      expect(built!.x + built!.width).toBeLessThanOrEqual(width);
      await noSideScroll(page);
    }
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    const built = await page.locator(".rio-hero-built").boundingBox();
    expect(Math.abs((built?.x ?? 0) - 120)).toBeLessThanOrEqual(2);
    expect(Math.abs((built?.width ?? 0) - 390)).toBeLessThanOrEqual(2);
  });

  test("mobile result and RIO glyphs keep an 8px gap while scrolling", async ({ page }) => {
    for (const viewport of [
      { width: 390, height: 844 },
      { width: 360, height: 800 },
    ]) {
      await page.setViewportSize(viewport);
      await page.goto("/");
      const heroHeight = await page.locator(".rio-hero").evaluate((node) => node.getBoundingClientRect().height);
      for (let y = 0; y <= heroHeight; y += 25) {
        await page.evaluate((scrollY) => window.scrollTo(0, scrollY), y);
        const result = await glyphBox(page, ".rio-hero-right span:last-child");
        const rio = await glyphBox(page, ".rio-hero-mark a");
        expect(result && rio).toBeTruthy();
        const overlapX = Math.min(result!.right, rio!.right) - Math.max(result!.left, rio!.left);
        if (overlapX > 0) {
          expect(rio!.top - result!.bottom).toBeGreaterThanOrEqual(8);
        }
      }
    }
  });

  test("homepage hero veil and shadow, other public scrims unchanged", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    const shadow = await page.locator(".rio-hero h1").evaluate((node) => getComputedStyle(node).textShadow);
    expect(shadow).not.toBe("none");
    const homeScrim = await page.locator(".rio-home-track .rio-home-scrim").evaluate((node) => getComputedStyle(node).backgroundColor);
    expect(homeScrim.replace(/\s/g, "")).toMatch(/rgba\(8,7,6,0\.28\)/);
    await page.goto("/about");
    const aboutScrim = await page.locator(".rio-public-page .rio-home-scrim").evaluate((node) => getComputedStyle(node).backgroundColor);
    expect(aboutScrim.replace(/\s/g, "")).toMatch(/rgba\(8,7,6,0\.55\)/);
  });

  test("about heading, CTAs, and quiet credit", async ({ page }) => {
    for (const width of [768, 1024, 1280, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto("/about");
      const heading = await page.locator(".rio-about-title h1").boundingBox();
      const card = await page.locator(".page-about .rio-card").first().boundingBox();
      expect(heading && card).toBeTruthy();
      expect(Math.abs(heading!.x - card!.x)).toBeLessThanOrEqual(2);
    }
    for (const viewport of [
      { width: 390, height: 844 },
      { width: 1440, height: 900 },
    ]) {
      await page.setViewportSize(viewport);
      await page.goto("/about");
      const create = page.locator(".rio-quick").getByRole("link", { name: "Create account" });
      const login = page.locator(".rio-quick").getByRole("link", { name: "Log in" });
      await expect(create).toBeVisible();
      await expect(login).toBeVisible();
      await expect(page.locator(".rio-quick").getByRole("link", { name: "Sign in" })).toHaveCount(0);
      const createBox = await create.boundingBox();
      const loginBox = await login.boundingBox();
      expect(Math.abs(createBox!.y - loginBox!.y)).toBeLessThanOrEqual(1);
      expect(Math.abs(createBox!.y + createBox!.height - (loginBox!.y + loginBox!.height))).toBeLessThanOrEqual(1);
      await expect(create).toHaveCSS("background-color", "rgb(244, 241, 238)");
    }
    await page.goto("/about");
    const credit = page.locator(".page-about .rio-photo-credit");
    await expect(credit).toBeVisible();
    await expect(credit).toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
    await expect(credit).toHaveCSS("border-top-width", "0px");
    await expect(credit).toHaveCSS("color", "rgb(255, 255, 255)");
    await expect(page.locator(".rio-about-band .rio-photo-credit")).toHaveCount(0);
    const inFooter = await credit.evaluate((node) => Boolean(node.closest(".rio-contact") || node.nextElementSibling?.classList.contains("rio-contact")));
    expect(inFooter).toBe(true);
  });

  test("footer links are at least 44px on public pages", async ({ page }) => {
    for (const viewport of [
      { width: 360, height: 800 },
      { width: 390, height: 844 },
    ]) {
      await page.setViewportSize(viewport);
      for (const path of PUBLIC_PAGES) {
        await page.goto(path);
        if (path === "/about") await expect(page.locator(".rio-about-title h1")).toBeVisible();
        const links = page.locator(
          ".rio-contact a, .rio-coach-band-links a, .rio-about-band-links a, .rio-public-support a, .rio-legal-links a",
        );
        const count = await links.count();
        expect(count).toBeGreaterThan(0);
        for (let i = 0; i < count; i += 1) {
          const box = await links.nth(i).boundingBox();
          if (!box) continue;
          expect(box.width).toBeGreaterThanOrEqual(44);
          expect(box.height).toBeGreaterThanOrEqual(44);
        }
      }
    }
  });

  test("tools plan link is a pill and the placeholder is readable", async ({ page }) => {
    await page.goto("/tools/800");
    const plan = page.getByRole("link", { name: "Build a full 800m plan →" });
    await expect(plan).toHaveAttribute("href", "/create-account");
    const box = await plan.boundingBox();
    expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
    await expect(plan).toHaveCSS("border-top-width", "1px");
    const placeholder = await page.locator(".rio-tool-card-live input").evaluate((node) => {
      const style = getComputedStyle(node, "::placeholder");
      const input = getComputedStyle(node);
      return { color: style.color, background: input.backgroundColor };
    });
    const ratio = contrastRatio(parseRgb(placeholder.color), parseRgb(placeholder.background)[0] === 0 ? [8, 7, 6] : parseRgb(placeholder.background));
    expect(ratio).toBeGreaterThanOrEqual(4.5);
  });
});
