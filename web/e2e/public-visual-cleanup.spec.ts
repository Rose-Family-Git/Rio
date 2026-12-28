import { expect, test, type Page } from "@playwright/test";

const HERO_VIEWPORTS = [
  { width: 1440, height: 900 },
  { width: 1440, height: 700 },
  { width: 1280, height: 800 },
  { width: 1280, height: 680 },
  { width: 768, height: 1024 },
  { width: 390, height: 844 },
  { width: 360, height: 800 },
  { width: 1024, height: 640 },
  { width: 1440, height: 760 },
  { width: 1440, height: 640 },
  { width: 1280, height: 720 },
  { width: 1280, height: 640 },
  { width: 768, height: 640 },
] as const;

const PAGE_VIEWPORTS = [
  { width: 1440, height: 900 },
  { width: 1280, height: 800 },
  { width: 768, height: 1024 },
  { width: 390, height: 844 },
  { width: 360, height: 800 },
] as const;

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

function boxesOverlap(
  a: { x: number; y: number; width: number; height: number },
  b: { x: number; y: number; width: number; height: number },
) {
  const overlapX = Math.min(a.x + a.width, b.x + b.width) - Math.max(a.x, b.x);
  const overlapY = Math.min(a.y + a.height, b.y + b.height) - Math.max(a.y, b.y);
  return overlapX > 0 && overlapY > 0;
}

async function waitForHome(page: Page) {
  await page.goto("/");
  await page.evaluate(() => document.fonts.ready);
  await page.evaluate(() => window.scrollTo(0, 0));
}

test.describe("public visual cleanup", () => {
  for (const viewport of HERO_VIEWPORTS) {
    test(`PVC-01 hero gaps at ${viewport.width}x${viewport.height}`, async ({ page }) => {
      await page.setViewportSize(viewport);
      await waitForHome(page);

      const plan = await glyphBox(page, ".rio-hero-left span:last-child");
      const built = await glyphBox(page, ".rio-hero-built-kicker");
      const race = await glyphBox(page, ".rio-hero-left span:first-child");
      const top = await page.locator("header.rio-public-top").boundingBox();
      const builtBox = await page.locator(".rio-hero-built").boundingBox();
      const cta = await page.locator(".rio-hero-cta").boundingBox();
      const go = await page.locator(".rio-hero .rio-hero-go").boundingBox();
      const cue = await page.locator(".rio-hero-scroll").boundingBox();
      expect(plan && built && race && top && builtBox && cta && go && cue).toBeTruthy();

      if (viewport.width >= 768) {
        expect(built!.top - plan!.bottom).toBeGreaterThanOrEqual(16);
        expect(race!.top - (top!.y + top!.height)).toBeGreaterThanOrEqual(8);
      }

      const builtRight = builtBox!.x + builtBox!.width;
      const builtBottom = builtBox!.y + builtBox!.height;
      const horizontalOverlap = Math.min(builtRight, cta!.x + cta!.width) - Math.max(builtBox!.x, cta!.x);
      if (horizontalOverlap > 0) {
        expect(cta!.y - builtBottom).toBeGreaterThanOrEqual(4);
      }

      expect(boxesOverlap(go!, cue!)).toBe(false);
      expect(cta!.y + cta!.height).toBeLessThanOrEqual(viewport.height - 8);
      const copy = await page.locator(".rio-hero-scroll-copy").boundingBox();
      expect(copy).toBeTruthy();
      expect(copy!.y + copy!.height).toBeLessThanOrEqual(viewport.height - 8);
    });
  }

  test("PVC-01 desktop hero matches main within 2px", async ({ page }) => {
    const expected = {
      "1440x900": {
        left: { x: 118, y: 230.88 },
        built: { x: 120, y: 505.7, width: 390 },
      },
      "1280x800": {
        built: { x: 48 },
      },
    } as const;

    await page.setViewportSize({ width: 1440, height: 900 });
    await waitForHome(page);
    const left = await page.locator(".rio-hero-left").boundingBox();
    const right = await page.locator(".rio-hero-right").boundingBox();
    const built = await page.locator(".rio-hero-built").boundingBox();
    const mark = await page.locator(".rio-hero-mark").boundingBox();
    const cta = await page.locator(".rio-hero-cta").boundingBox();
    const scroll = await page.locator(".rio-hero-scroll").boundingBox();
    expect(left && right && built && mark && cta && scroll).toBeTruthy();
    expect(Math.abs(built!.x - expected["1440x900"].built.x)).toBeLessThanOrEqual(2);
    expect(Math.abs(built!.width - expected["1440x900"].built.width)).toBeLessThanOrEqual(2);
    expect(Math.abs(built!.y - expected["1440x900"].built.y)).toBeLessThanOrEqual(2);
    expect(Math.abs(left!.x - expected["1440x900"].left.x)).toBeLessThanOrEqual(2);
    expect(Math.abs(left!.y - expected["1440x900"].left.y)).toBeLessThanOrEqual(2);
    expect(Math.abs(cta!.y - 776)).toBeLessThanOrEqual(2);
    expect(Math.abs(mark!.y - 471.5)).toBeLessThanOrEqual(2);

    await page.setViewportSize({ width: 1280, height: 800 });
    await waitForHome(page);
    const left1280 = await page.locator(".rio-hero-left").boundingBox();
    const built1280 = await page.locator(".rio-hero-built").boundingBox();
    const cta1280 = await page.locator(".rio-hero-cta").boundingBox();
    expect(left1280 && built1280 && cta1280).toBeTruthy();
    expect(Math.abs(built1280!.x - 120)).toBeLessThanOrEqual(2);
    expect(Math.abs(built1280!.y - 423.7)).toBeLessThanOrEqual(2);
    expect(Math.abs(left1280!.x - 118)).toBeLessThanOrEqual(2);
    expect(Math.abs(cta1280!.y - 676)).toBeLessThanOrEqual(2);
  });

  test("PVC-01 phone hero stays stacked", async ({ page }) => {
    for (const viewport of [
      { width: 390, height: 844 },
      { width: 360, height: 800 },
    ]) {
      await page.setViewportSize(viewport);
      await waitForHome(page);
      const left = await page.locator(".rio-hero-left").boundingBox();
      const right = await page.locator(".rio-hero-right").boundingBox();
      const mark = await page.locator(".rio-hero-mark").boundingBox();
      const built = await page.locator(".rio-hero-built").boundingBox();
      expect(left && right && mark && built).toBeTruthy();
      expect(left!.y).toBeLessThan(right!.y);
      expect(right!.y).toBeLessThan(mark!.y);
      expect(mark!.y).toBeLessThan(built!.y);
    }
  });

  for (const viewport of PAGE_VIEWPORTS) {
    test(`PVC-02 sample week spacing at ${viewport.width}x${viewport.height}`, async ({ page }) => {
      await page.setViewportSize(viewport);
      await waitForHome(page);
      const week = page.locator(".rio-sample-week");
      await week.scrollIntoViewIfNeeded();
      await expect(week.locator("[data-reveal='week-row']").last()).toHaveClass(/is-in/);
      await page.waitForTimeout(250);
      const last = await week.locator("li").last().boundingBox();
      const caption = await week.locator("p").boundingBox();
      expect(last && caption).toBeTruthy();
      expect(caption!.y - (last!.y + last!.height)).toBeGreaterThanOrEqual(24);
      await expect(page.getByText("A sample week. Your season is built from your own times.")).toBeVisible();

      const margin = await week.locator("ul").evaluate((node) => getComputedStyle(node).marginBottom);
      expect(margin).toBe("32px");

      const during = await page.evaluate(() => {
        const row = document.querySelector(".rio-sample-week li:last-child");
        const captionNode = document.querySelector(".rio-sample-week p");
        if (!(row instanceof HTMLElement) || !(captionNode instanceof HTMLElement)) return null;
        const previous = row.style.transform;
        row.style.transform = "translateY(20px)";
        const rowBox = row.getBoundingClientRect();
        const captionBox = captionNode.getBoundingClientRect();
        row.style.transform = previous;
        return captionBox.top - rowBox.bottom;
      });
      expect(during ?? -1).toBeGreaterThan(0);
    });
  }

  for (const viewport of [
    { width: 1440, height: 900 },
    { width: 1280, height: 800 },
    { width: 768, height: 1024 },
  ]) {
    test(`PVC-02 equal card heights at ${viewport.width}x${viewport.height}`, async ({ page }) => {
      await page.setViewportSize(viewport);
      await waitForHome(page);
      await page.locator(".rio-idea2-split").scrollIntoViewIfNeeded();
      await expect(page.locator(".rio-sample-week")).toHaveClass(/is-in/);
      await expect(page.locator(".rio-idea2-splits")).toHaveClass(/is-in/);
      await page.waitForTimeout(250);
      const week = await page.locator(".rio-sample-week").boundingBox();
      const splits = await page.locator(".rio-idea2-splits").boundingBox();
      expect(week && splits).toBeTruthy();
      expect(Math.abs(week!.y - splits!.y)).toBeLessThanOrEqual(1);
      expect(Math.abs(week!.y + week!.height - (splits!.y + splits!.height))).toBeLessThanOrEqual(1);
    });
  }

  for (const viewport of [
    { width: 768, height: 1024 },
    { width: 390, height: 844 },
    { width: 360, height: 800 },
  ]) {
    test(`PVC-03 tap targets at ${viewport.width}x${viewport.height}`, async ({ page }) => {
      await page.setViewportSize(viewport);
      await waitForHome(page);
      const cue = await page.locator(".rio-hero-scroll").boundingBox();
      expect(cue?.height ?? 0).toBeGreaterThanOrEqual(44);
      const copy = await page.locator(".rio-hero-scroll-copy").boundingBox();
      expect(copy).toBeTruthy();
      expect(viewport.height - (copy!.y + copy!.height)).toBeGreaterThanOrEqual(8);

      await page.locator(".rio-home-coach").scrollIntoViewIfNeeded();
      const coach = await page.locator(".rio-home-coach").boundingBox();
      expect(coach?.height ?? 0).toBeGreaterThanOrEqual(44);
    });
  }

  for (const viewport of [
    { width: 390, height: 844 },
    { width: 360, height: 800 },
  ]) {
    test(`PVC-03 preview CTA stays one line at ${viewport.width}x${viewport.height}`, async ({ page }) => {
      await page.setViewportSize(viewport);
      await waitForHome(page);
      const race = new Date();
      race.setDate(race.getDate() + 21);
      const raceDate = `${race.getFullYear()}-${String(race.getMonth() + 1).padStart(2, "0")}-${String(race.getDate()).padStart(2, "0")}`;
      await page.locator("#preview-current").fill("2:02.9");
      await page.locator("#preview-goal").fill("1:55.0");
      await page.locator("#preview-race").fill(raceDate);
      const button = page.getByRole("button", { name: "Build your full season" });
      await expect(button).toBeVisible();
      const box = await button.boundingBox();
      expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
      const lines = await button.evaluate((node) => {
        const range = document.createRange();
        range.selectNodeContents(node);
        return range.getClientRects().length;
      });
      expect(lines).toBe(1);
    });
  }

  for (const viewport of PAGE_VIEWPORTS) {
    test(`PVC-04 about heading and links at ${viewport.width}x${viewport.height}`, async ({ page }) => {
      await page.setViewportSize(viewport);
      await page.goto("/about");
      await page.evaluate(() => document.fonts.ready);
      await page.waitForTimeout(400);
      const banner = await page.locator(".rio-about-banner").boundingBox();
      const heading = await page.locator(".rio-about-title h1").boundingBox();
      const eyebrow = await page.locator(".rio-about-title .rio-index").boundingBox();
      const card = await page.locator(".page-about .rio-card").first().boundingBox();
      expect(banner && heading && eyebrow && card).toBeTruthy();
      const below = banner!.y + banner!.height - (heading!.y + heading!.height);
      const above = eyebrow!.y - banner!.y;
      expect(below).toBeGreaterThanOrEqual(20);
      expect(Math.abs(below - above)).toBeLessThanOrEqual(4);
      expect(Math.abs(heading!.x - card!.x)).toBeLessThanOrEqual(2);
      await expect(page.locator(".rio-about-band").getByRole("link", { name: "800m Splits" })).toHaveCount(0);
      await expect(page.locator("main").getByRole("link", { name: "800m Splits" })).toHaveCount(1);
      await expect(page.getByText("ABOUT", { exact: true })).toBeVisible();
      await expect(page.getByText("There is no live chat, and a reply is not promised.")).toBeVisible();

      if (viewport.width <= 390) {
        const splits = await page.locator(".rio-contact").getByRole("link", { name: "800m Splits" }).boundingBox();
        const privacy = await page.locator(".rio-contact").getByRole("link", { name: "Privacy" }).boundingBox();
        const terms = await page.locator(".rio-contact").getByRole("link", { name: "Terms" }).boundingBox();
        expect(splits && privacy && terms).toBeTruthy();
        expect(Math.abs(splits!.y - privacy!.y)).toBeLessThanOrEqual(2);
        expect(Math.abs(privacy!.y - terms!.y)).toBeLessThanOrEqual(2);
      }
    });
  }

  for (const viewport of [
    { width: 1440, height: 900 },
    { width: 1280, height: 800 },
    { width: 768, height: 1024 },
    { width: 390, height: 844 },
    { width: 360, height: 800 },
  ]) {
    test(`PVC-05 wordmark centered at ${viewport.width}x${viewport.height}`, async ({ page }) => {
      for (const path of ["/about", "/for-coaches"]) {
        await page.setViewportSize(viewport);
        await page.goto(path);
        await page.evaluate(() => document.fonts.ready);
        const brand = await page.locator(".rio-public-top-brand").boundingBox();
        const login = await page.locator(".rio-public-top-login").boundingBox();
        expect(brand && login).toBeTruthy();
        const pageCenter = await page.evaluate(() => document.documentElement.clientWidth / 2);
        expect(Math.abs(brand!.x + brand!.width / 2 - pageCenter)).toBeLessThanOrEqual(2);
        expect(brand!.x + brand!.width).toBeLessThanOrEqual(login!.x + 1);
        if (viewport.width <= 390) {
          const menu = await page.getByRole("button", { name: "Menu" }).boundingBox();
          expect(menu).toBeTruthy();
          expect(brand!.x + brand!.width).toBeLessThanOrEqual(menu!.x + 1);
        }
      }
    });
  }

  test("PVC-05 coaches copy and create account label", async ({ page }) => {
    await page.goto("/for-coaches");
    await expect(
      page.getByText(
        "Each linked athlete's plan sessions, the results they typed and whether that day was on track, not hitting, or smashing, and the exercises, races, events, and workouts the coach placed.",
      ),
    ).toBeVisible();
    await expect(page.getByRole("link", { name: "Create account" })).toHaveAttribute("href", "/create-account");
    await expect(page.getByText("FOR COACHES", { exact: true })).toBeVisible();
    await expect(page.locator(".rio-coach-num", { hasText: "01" })).toBeVisible();
    await expect(page.locator(".rio-coach-num", { hasText: "04" })).toBeVisible();
  });

  for (const viewport of [
    { width: 768, height: 1024 },
    { width: 390, height: 844 },
    { width: 360, height: 800 },
  ]) {
    test(`PVC-06 legal links and Google note at ${viewport.width}x${viewport.height}`, async ({ page }) => {
      await page.setViewportSize(viewport);
      await page.goto("/create-account");
      const terms = page.locator('.rio-legal-check a[href="/terms"]');
      const privacy = page.locator('.rio-legal-check a[href="/privacy"]');
      const termsBox = await terms.boundingBox();
      const privacyBox = await privacy.boundingBox();
      const check = await page.locator(".rio-legal-check input").boundingBox();
      const submit = await page.getByRole("button", { name: "Create account" }).boundingBox();
      expect(termsBox && privacyBox && check && submit).toBeTruthy();
      expect(termsBox!.height).toBeGreaterThanOrEqual(44);
      expect(privacyBox!.height).toBeGreaterThanOrEqual(44);
      expect(boxesOverlap(termsBox!, check!)).toBe(false);
      expect(boxesOverlap(privacyBox!, submit!)).toBe(false);

      const google = page.getByRole("button", { name: "Continue with Google" });
      if ((await google.count()) > 0) {
        const note = page.locator(".rio-google-privacy");
        await expect(note).toContainText("Google sign-in loads only after you tap Continue with Google.");
        await expect(note.getByRole("link", { name: "Privacy Policy" })).toHaveAttribute("href", "/privacy");
        const noteBox = await note.boundingBox();
        const line = await note.evaluate((node) => Number.parseFloat(getComputedStyle(node).lineHeight) || 24);
        expect((noteBox?.height ?? 999) / line).toBeLessThanOrEqual(2.2);
      }

      await page.goto("/sign-in");
      if ((await page.getByRole("button", { name: "Continue with Google" }).count()) > 0) {
        const note = page.locator(".rio-google-privacy");
        await expect(note).toContainText("See the Privacy Policy for details.");
        await expect(note.getByRole("link", { name: "Privacy Policy" })).toHaveAttribute("href", "/privacy");
      }
    });
  }

  test("PVC-06 privacy keeps the full Google cookie sentence", async ({ page }) => {
    await page.goto("/privacy");
    await expect(
      page.getByText(
        "Google's sign-in script loads only after you tap Continue with Google. Google then receives the email and name for the account you pick, and may set a g_state cookie.",
      ),
    ).toBeVisible();
  });
});
