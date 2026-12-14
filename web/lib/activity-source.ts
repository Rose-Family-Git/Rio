/** Which connect option Settings and empty states lead with. D-IC6, D-STR5. */

export const INTERVALS_CONNECT = "Connect Intervals.icu";
export const INTERVALS_CONNECTED = "Connected.";

export const INTERVALS_EMPTY = {
  label: "Intervals.icu isn't connected",
  lead: "No runs yet.",
  rest: "Connect Intervals.icu and your runs will show up here, matched to your plan.",
  link: "Connect Intervals.icu in Settings",
} as const;

export const STRAVA_EMPTY = {
  label: "Strava isn't connected",
  lead: "No runs yet.",
  rest: "Connect Strava and your runs will show up here, matched to your plan.",
  link: "Connect Strava in Settings",
} as const;

export const INTRO_STRAVA: readonly [string, string] = [
  "Connect Strava",
  "In Settings, connect Strava so your runs show up.",
];

export const INTRO_INTERVALS: readonly [string, string] = [
  "Connect Intervals.icu",
  "In Settings, connect Intervals.icu so your runs show up.",
];

export type IntervalsProbe =
  | { configured: false }
  | { configured: true; connected: boolean; problem: string };

export type ActivitySource = {
  primary: "strava" | "intervals";
  showIntervals: boolean;
  offerStravaConnect: boolean;
};

/** A closed probe keeps Strava. An open probe demotes the Strava connect button. */
export function activitySource(probe: IntervalsProbe): ActivitySource {
  if (!probe.configured) {
    return { primary: "strava", showIntervals: false, offerStravaConnect: true };
  }
  return { primary: "intervals", showIntervals: true, offerStravaConnect: false };
}

export function introStep(showIntervals: boolean): readonly [string, string] {
  return showIntervals ? INTRO_INTERVALS : INTRO_STRAVA;
}

/** Drop a line that tells a new runner to connect Strava. Other Strava lines stay. */
export function withoutStravaPrompt<T extends string>(lines: readonly T[], showIntervals: boolean): T[] {
  if (!showIntervals) return [...lines];
  return lines.filter((line) => !line.startsWith("Connect Strava"));
}
