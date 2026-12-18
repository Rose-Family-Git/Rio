/** VIS-15. One primary per state on the remaining pages, and the photo crops. */

export const VIS15 = "rio-vis15";

/** About stadium. Keeps the roof and the near track in the banner. */
export const ABOUT_CROP = "center 46%";

/** Creators start. Keeps the runner and the blocks in a short frame. */
export const CREATORS_CROP = "center 58%";

export function aboutAccountClass(prompts: boolean, which: "create" | "sign-in"): "rio-primary" | "rio-secondary" {
  if (prompts && which === "create") return "rio-primary";
  return "rio-secondary";
}

/** Easy pace is the profile primary. The goal save stays a second action. */
export function profileSaveClass(which: "pace" | "goal"): "rio-primary" | "rio-secondary" {
  return which === "pace" ? "rio-primary" : "rio-secondary";
}

/**
 * Change password is the settings primary.
 * Change email is the second account submit.
 * When Connect with Strava is on screen, that button stays the primary.
 */
export function settingsSubmitClass(
  which: "password" | "email",
  stravaConnectVisible: boolean,
): "rio-primary" | "rio-secondary" {
  if (which === "password" && !stravaConnectVisible) return "rio-primary";
  return "rio-secondary";
}

/** Load season is the admin primary. Save photos is the second tool. */
export function adminActionClass(which: "season" | "photos"): "rio-primary" | "rio-secondary" {
  return which === "season" ? "rio-primary" : "rio-secondary";
}

/** The first held review is the publish primary. Later cards stay secondary. */
export function reviewPublishClass(index: number): "rio-primary" | "rio-secondary" {
  return index === 0 ? "rio-primary" : "rio-secondary";
}
