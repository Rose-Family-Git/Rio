/** Fake HR-upgrade mockup. These people and numbers are not accounts or health records. */

export type QueryValue = string | string[] | undefined;

export function one(value: QueryValue): string {
  const raw = Array.isArray(value) ? value[0] : value;
  return typeof raw === "string" ? raw.trim() : "";
}

export const FAKE_RUNNER = {
  name: "Avery Sample",
  email: "avery.sample@example.com",
  username: "averysample",
  team: "North Loop Club",
  goals: "I coach adults at a small club and want an 800 plan they can follow together.",
} as const;

export const TERMS_ERROR = "Please agree to the Terms and Privacy Policy to continue.";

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

export const LTHR_HELP =
  "Your threshold heart rate is about your average heart rate for the last 20 minutes of a hard 30-minute solo effort.";

export const SWITCH_PROMPT = "Switching will replace your edited zones.";

export const SAFETY_NOTE =
  "This is not medical advice. Stop and seek help if your heart rate stays unusually high or you feel unwell.";

export const HEART_RATE_COPY =
  "Resting and max heart rate set five Karvonen zones. Skip this if you have no monitor, and RIO keeps using your easy pace.";

export const METHOD_KARVONEN = "Zones use the Karvonen (heart rate reserve) method.";

export const METHOD_LTHR = "Zones use threshold heart rate (LTHR).";

export type ZoneRow = {
  zone: number;
  name: string;
  lowBpm: number;
  highBpm: number;
  meta: string;
};

export const KARVONEN_ZONES: readonly ZoneRow[] = [
  { zone: 1, name: "Recovery", lowBpm: 120, highBpm: 132, meta: "50–60% of heart-rate reserve" },
  { zone: 2, name: "Easy / long", lowBpm: 132, highBpm: 144, meta: "60–70% of heart-rate reserve" },
  { zone: 3, name: "Tempo", lowBpm: 144, highBpm: 156, meta: "70–80% of heart-rate reserve" },
  { zone: 4, name: "Threshold", lowBpm: 156, highBpm: 168, meta: "80–90% of heart-rate reserve" },
  { zone: 5, name: "VO2max / race", lowBpm: 168, highBpm: 180, meta: "90–100% of heart-rate reserve" },
];

export const LTHR_170_ZONES: readonly ZoneRow[] = [
  { zone: 1, name: "Recovery", lowBpm: 30, highBpm: 144, meta: "Below 85% of LTHR" },
  { zone: 2, name: "Easy / long", lowBpm: 145, highBpm: 152, meta: "85–89% of LTHR" },
  { zone: 3, name: "Tempo", lowBpm: 153, highBpm: 161, meta: "90–94% of LTHR" },
  { zone: 4, name: "Threshold", lowBpm: 162, highBpm: 169, meta: "95–99% of LTHR" },
  { zone: 5, name: "VO2max / race", lowBpm: 170, highBpm: 230, meta: "100% of LTHR and above" },
];

export const LTHR_165_ZONES: readonly ZoneRow[] = [
  { zone: 1, name: "Recovery", lowBpm: 30, highBpm: 139, meta: "Below 85% of LTHR" },
  { zone: 2, name: "Easy / long", lowBpm: 140, highBpm: 148, meta: "85–89% of LTHR" },
  { zone: 3, name: "Tempo", lowBpm: 149, highBpm: 156, meta: "90–94% of LTHR" },
  { zone: 4, name: "Threshold", lowBpm: 157, highBpm: 164, meta: "95–99% of LTHR" },
  { zone: 5, name: "VO2max / race", lowBpm: 165, highBpm: 230, meta: "100% of LTHR and above" },
];

function roundHalfUp(value: number): number {
  return Math.floor(value + 0.5);
}

/** Contiguous Friel-to-Rio LTHR edges. Fake preview math only. */
export function lthrZonesFor(lthr: number): ZoneRow[] {
  const whole = roundHalfUp(lthr);
  const c1 = roundHalfUp(0.85 * whole);
  const c2 = roundHalfUp(0.9 * whole);
  const c3 = roundHalfUp(0.95 * whole);
  const c4 = whole;
  return [
    { zone: 1, name: "Recovery", lowBpm: 30, highBpm: c1 - 1, meta: "Below 85% of LTHR" },
    { zone: 2, name: "Easy / long", lowBpm: c1, highBpm: c2 - 1, meta: "85–89% of LTHR" },
    { zone: 3, name: "Tempo", lowBpm: c2, highBpm: c3 - 1, meta: "90–94% of LTHR" },
    { zone: 4, name: "Threshold", lowBpm: c3, highBpm: c4 - 1, meta: "95–99% of LTHR" },
    { zone: 5, name: "VO2max / race", lowBpm: c4, highBpm: 230, meta: "100% of LTHR and above" },
  ];
}

export const CUSTOM_KARVONEN_ZONES: readonly ZoneRow[] = [
  { zone: 1, name: "Recovery", lowBpm: 118, highBpm: 132, meta: "Edited boundary" },
  { zone: 2, name: "Easy / long", lowBpm: 133, highBpm: 144, meta: "Edited boundary" },
  { zone: 3, name: "Tempo", lowBpm: 145, highBpm: 156, meta: "Edited boundary" },
  { zone: 4, name: "Threshold", lowBpm: 157, highBpm: 168, meta: "Edited boundary" },
  { zone: 5, name: "VO2max / race", lowBpm: 169, highBpm: 180, meta: "Edited boundary" },
];

export type RoleId =
  | "email"
  | "google"
  | "existing"
  | "username"
  | "no-monitor"
  | "lthr-only"
  | "index";

export const ROLES: readonly { id: RoleId; label: string; href: string }[] = [
  { id: "email", label: "New email signup", href: "/mockups/hr-upgrade/hr-a01" },
  { id: "google", label: "Google signup", href: "/mockups/hr-upgrade/hr-a03?role=google" },
  { id: "existing", label: "Existing account", href: "/mockups/hr-upgrade/hr-a03?role=existing" },
  { id: "username", label: "Username step", href: "/mockups/hr-upgrade/hr-a03?role=username" },
  { id: "no-monitor", label: "No-monitor runner", href: "/mockups/hr-upgrade/hr-a06" },
  { id: "lthr-only", label: "LTHR-only runner", href: "/mockups/hr-upgrade/hr-a07?mode=lthr&runner=lthr-only" },
];

export type GateRole = "google" | "existing" | "username" | "reprompt";

export function gateRole(value: QueryValue): GateRole {
  const raw = one(value);
  if (raw === "existing" || raw === "username" || raw === "reprompt") return raw;
  return "google";
}

export const GATE_LEDE: Record<GateRole, string> = {
  google: "This Google sign-up still needs the Terms and Privacy Policy.",
  existing: "This account has not agreed to the current Terms and Privacy Policy.",
  username: "Agree first. The username step comes after.",
  reprompt: "The Terms or Privacy Policy changed. Please agree again.",
};

export type CheckState = "unchecked" | "error" | "checked";

export function checkState(value: QueryValue): CheckState {
  const raw = one(value);
  if (raw === "error" || raw === "checked") return raw;
  return "unchecked";
}

export type ToggleState = "off" | "on";

export function toggleState(value: QueryValue): ToggleState {
  return one(value) === "on" ? "on" : "off";
}

export type PrivacyState = "off" | "on" | "confirm" | "deleted";

export function privacyState(value: QueryValue): PrivacyState {
  const raw = one(value);
  if (raw === "on" || raw === "confirm" || raw === "deleted") return raw;
  return "off";
}

export type LthrMode = "karvonen" | "lthr" | "lthr-165" | "switch";

export function lthrMode(value: QueryValue): LthrMode {
  const raw = one(value);
  if (raw === "lthr" || raw === "lthr-165" || raw === "switch") return raw;
  return "karvonen";
}

export type SuggestState = "shown" | "accepted" | "kept" | "dismissed";

export function suggestState(value: QueryValue): SuggestState {
  const raw = one(value);
  if (raw === "accepted" || raw === "kept" || raw === "dismissed") return raw;
  return "shown";
}

export const SUGGESTED_LTHR = 176;
export const CURRENT_LTHR = 170;

export const INDEX_LINKS: readonly { href: string; label: string }[] = [
  { href: "/mockups/hr-upgrade/hr-a01", label: "HR-A01 /create-account, Terms unchecked" },
  { href: "/mockups/hr-upgrade/hr-a01?state=error", label: "HR-A01 Submit while unchecked" },
  { href: "/mockups/hr-upgrade/hr-a01?state=checked", label: "HR-A01 Terms checked" },
  { href: "/mockups/hr-upgrade/hr-a02", label: "HR-A02 /coach-signup, Terms unchecked" },
  { href: "/mockups/hr-upgrade/hr-a02?state=error", label: "HR-A02 Submit while unchecked" },
  { href: "/mockups/hr-upgrade/hr-a02?state=checked", label: "HR-A02 Terms checked" },
  { href: "/mockups/hr-upgrade/hr-a03?role=google", label: "HR-A03 Before you start, Google signup" },
  { href: "/mockups/hr-upgrade/hr-a03?role=existing", label: "HR-A03 Existing account on next login" },
  { href: "/mockups/hr-upgrade/hr-a03?role=username", label: "HR-A03 Account owing /username" },
  { href: "/mockups/hr-upgrade/hr-a03?role=reprompt", label: "HR-A03 Re-prompt for an older legal version" },
  { href: "/mockups/hr-upgrade/hr-a04", label: "HR-A04 /heart-rate toggle off" },
  { href: "/mockups/hr-upgrade/hr-a04?state=on", label: "HR-A04 /heart-rate toggle on" },
  { href: "/mockups/hr-upgrade/hr-a05", label: "HR-A05 Settings Privacy, toggle off" },
  { href: "/mockups/hr-upgrade/hr-a05?state=on", label: "HR-A05 Settings Privacy, toggle on" },
  { href: "/mockups/hr-upgrade/hr-a05?state=confirm", label: "HR-A05 Delete confirm" },
  { href: "/mockups/hr-upgrade/hr-a05?state=deleted", label: "HR-A05 Heart-rate details deleted" },
  { href: "/mockups/hr-upgrade/hr-a06", label: "HR-A06 No-monitor runner" },
  { href: "/mockups/hr-upgrade/hr-a07", label: "HR-A07 Zone mode, Karvonen default" },
  { href: "/mockups/hr-upgrade/hr-a07?mode=lthr", label: "HR-A07 LTHR 170 zone table" },
  { href: "/mockups/hr-upgrade/hr-a07?mode=lthr-165", label: "HR-A07 LTHR 165 zone table" },
  { href: "/mockups/hr-upgrade/hr-a07?mode=lthr&runner=lthr-only", label: "HR-A07 LTHR-only save" },
  { href: "/mockups/hr-upgrade/hr-a07?mode=switch", label: "HR-A07 Switch prompt for edited zones" },
  { href: "/mockups/hr-upgrade/hr-a08", label: "HR-A08 Suggestion card shown" },
  { href: "/mockups/hr-upgrade/hr-a08?state=accepted", label: "HR-A08 Suggestion accepted" },
  { href: "/mockups/hr-upgrade/hr-a08?state=kept", label: "HR-A08 Suggestion kept" },
  { href: "/mockups/hr-upgrade/hr-a08?state=dismissed", label: "HR-A08 Suggestion dismissed" },
];
