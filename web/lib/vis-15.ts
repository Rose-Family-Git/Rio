/** VIS-15. One primary per state on the remaining pages, and the photo crops. */

export const VIS15 = "rio-vis15";

/** About stadium. Keeps the roof and the near track in the banner. */
export const ABOUT_CROP = "center 46%";

/** Creators portrait. Keeps the head, bow tie, and skyline in a 4:5 frame. */
export const CREATORS_CROP = "center top";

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
 */
export function settingsSubmitClass(
  which: "password" | "email",
): "rio-primary" | "rio-secondary" {
  if (which === "password") return "rio-primary";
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
