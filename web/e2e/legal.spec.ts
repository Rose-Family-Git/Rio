import { expect, test } from "@playwright/test";
import { ONE_MESSAGE } from "../lib/product-message";

test("privacy and terms are public pages with footer links", async ({ page }) => {
  await page.goto("/privacy");
  await expect(page.getByRole("note")).toHaveCount(0);
  await expect(page.getByText("DRAFT")).toHaveCount(0);
  await expect(page.getByText("For review")).toHaveCount(0);
  await expect(page.getByText("Not in effect")).toHaveCount(0);
  await expect(page.getByText("[COMPANY NAME]")).toHaveCount(0);
  await expect(page.getByText("[CONTACT EMAIL]")).toHaveCount(0);
  await expect(page.getByText("Short notes from a model")).toHaveCount(0);
  await expect(page.getByText("Jay")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Privacy policy" })).toBeVisible();
  await expect(page.getByText("Updated December 19, 2026.")).toBeVisible();
  await expect(page.getByText("Chase Rose, an individual")).toBeVisible();
  await expect(page.getByText("riorunning.app@gmail.com").first()).toBeVisible();
  await expect(page.getByText("The governing law chosen here is the law of the State of California.")).toBeVisible();
  await expect(page.getByText("RIO is not directed to children under 13.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Public username" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Reviews" })).toBeVisible();
  await expect(page.getByText("Keep my review").first()).toBeVisible();
  await expect(page.getByText("The box starts unchecked.")).toBeVisible();
  await expect(
    page.getByText("Google's sign-in script loads only after you tap Continue with Google"),
  ).toBeVisible();
  await expect(page.getByText("mailing address")).toHaveCount(0);
  await expect(page.getByText("RIO no longer connects to Strava").first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Intervals.icu" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Teams" })).toBeVisible();
  await expect(page.getByText("both confirm that you are 18 or older")).toBeVisible();
  await expect(page.getByText("You cannot grant that role to yourself.")).toBeVisible();
  await expect(page.getByText("not shown to a coach")).toBeVisible();
  await expect(page.getByText("ACTIVITY:READ").first()).toBeVisible();
  await expect(page.getByText("Those activities and that token stay until you disconnect Intervals.icu or delete the account.")).toBeVisible();
  await expect(page.getByText("A run from a Garmin device is shown as Garmin, and as Garmin plus the device model when the model is known.")).toBeVisible();
  await expect(page.getByText("ACTIVITY:WRITE")).toHaveCount(0);
  await expect(page.getByText("Photo by")).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Terms" }).first()).toBeVisible();

  await page.goto("/terms");
  await expect(page.getByRole("note")).toHaveCount(0);
  await expect(page.getByText("DRAFT")).toHaveCount(0);
  await expect(page.getByText("Short notes from a model")).toHaveCount(0);
  await expect(page.getByText("Jay")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Terms" })).toBeVisible();
  await expect(page.getByText("Updated December 19, 2026.").first()).toBeVisible();
  await expect(page.getByText(ONE_MESSAGE).first()).toBeVisible();
  await expect(page.getByText("Users must be at least 13.")).toBeVisible();
  await expect(page.getByText("Chase Rose, an individual")).toBeVisible();
  await expect(page.getByText("The governing law chosen here is the law of the State of California.")).toBeVisible();
  await expect(page.getByText("No warranty, liability cap, or refund rule is stated, because none is decided.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Teams" })).toBeVisible();
  await expect(page.getByText("You cannot set that role yourself.")).toBeVisible();
  await expect(page.getByText("A coach exercise does not change a mark.")).toBeVisible();
  await expect(page.getByText("Using Teams does not make these terms a contract.")).toBeVisible();
  await expect(page.getByText("A signed-in account can post one public review.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Intervals.icu" })).toBeVisible();
  await expect(page.getByText("ACTIVITY:READ").first()).toBeVisible();
  await expect(page.getByText("Photo by")).toHaveCount(0);

  await page.goto("/");
  await expect(page.getByRole("link", { name: "Privacy" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Terms" })).toBeVisible();
  await expect(page.getByText("Photo by Giant Asparagus on Pexels")).toBeVisible();
  await page.getByRole("button", { name: "Get started" }).click();
  await expect(page).toHaveURL(/\/sign-in/);
  await expect(page.getByRole("link", { name: "Privacy" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Terms" })).toBeVisible();

  await page.goto("/create-account");
  await expect(page.getByRole("link", { name: "Privacy" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Terms" })).toBeVisible();
  await expect(page.getByText("Photo by Steve Pancrate on Pexels")).toBeVisible();
});
