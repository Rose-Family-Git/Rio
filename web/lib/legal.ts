export { LEGAL_VERSION } from "./legal-copy";

export const TERMS_ERROR = "Please agree to the Terms and Privacy Policy to continue.";

export const AGE_ERROR = "Confirm you are 13 or older.";

export const AGE_LABEL = "I confirm I am 13 or older";

export const GATE_LINES = [
  "Rio gives training guidance. It is not medical advice.",
  "Rio is for people 13 and older.",
  "Rio does not sell or share your data, and shows no ads.",
  "Heart-rate details from your watch are saved only if you turn that on separately.",
  "You can delete your account and data from Settings.",
] as const;

export const HR_OPT_IN_LABEL = "Save detailed heart-rate data";

export const HR_OPT_IN_HELP =
  "Saves second-by-second heart rate from your watch runs and your resting heart-rate history, so Rio can show time in zone, drift and trend hints. Kept for 90 days (second-by-second data). You can turn this off and delete it any time.";

export const DELETE_CONFIRM = "Delete saved heart-rate details and resting heart-rate history? Your zones stay.";

export const DELETE_DONE = "Heart-rate details deleted.";

export function needsTerms(athlete: { legal_accepted?: boolean } | null | undefined): boolean {
  return athlete != null && athlete.legal_accepted === false;
}
