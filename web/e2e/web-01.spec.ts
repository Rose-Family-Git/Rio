import { expect, test } from "@playwright/test";

const REDIRECTS = [
  ["/login", "/sign-in"],
  ["/signup", "/create-account"],
  ["/calculator", "/tools/800"],
  ["/800", "/tools/800"],
  ["/how-it-works", "/about"],
  ["/pricing", "/about"],
  ["/800m-splits", "/tools/800"],
] as const;

test("signed-out home puts Get started under the subheadline and links the 800 tool", async ({ page, request }) => {
  const html = await (await request.get("/")).text();
  expect(html).toContain("Get started");
  expect(html).toContain("Free while in beta.");
  expect(html).toContain("Built for the 800");
  expect(html).toContain("Sample week 1");
  expect(html).toContain("Intervals.icu");
  expect(html).toContain('href="/tools/800"');
  expect(html).not.toContain('href="/reviews"');

  await page.goto("/");
  const support = page.locator(".rio-splash-support");
  const button = page.getByRole("button", { name: "Get started" });
  await expect(support).toBeVisible();
  await expect(button).toBeVisible();
  const supportBox = await support.boundingBox();
  const buttonBox = await button.boundingBox();
  expect(buttonBox && supportBox ? buttonBox.y >= supportBox.y + supportBox.height - 1 : false).toBe(true);
  await expect(page.locator(".rio-splash-copy").getByText(/a reply is not promised/)).toHaveCount(0);
  await expect(page.getByText(/a reply is not promised/)).toHaveCount(0);
  await page.getByRole("link", { name: "800m Splits" }).first().click();
  await expect(page).toHaveURL(/\/tools\/800$/);
});

test("about, more, and the footer link the 800 splits page", async ({ page }) => {
  await page.goto("/about");
  await expect(page.getByRole("link", { name: "800m Splits" }).first()).toHaveAttribute("href", "/tools/800");

  await page.goto("/tools/800");
  await expect(page.getByRole("link", { name: "800m Splits" }).first()).toHaveAttribute("href", "/tools/800");
});

test("the guessed URLs are permanent redirects", async ({ request }) => {
  for (const [source, destination] of REDIRECTS) {
    const response = await request.get(source, { maxRedirects: 0 });
    expect(response.status(), source).toBe(308);
    expect(response.headers().location, source).toMatch(new RegExp(`${destination}/?$`));
  }
});
