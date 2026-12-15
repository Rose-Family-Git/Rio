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

/** Plan's missing-connection card. A closed guard keeps today's Strava sentences. */
export const PLAN_CONNECT_STRAVA = {
  label: STRAVA_EMPTY.label,
  note: "Connect Strava in Settings to see your runs here.",
} as const;

export const PLAN_CONNECT_INTERVALS = {
  label: INTERVALS_EMPTY.label,
  note: "Connect Intervals.icu in Settings to see your runs here.",
} as const;

export function planConnectCard(showIntervals: boolean): { label: string; note: string } {
  return showIntervals ? PLAN_CONNECT_INTERVALS : PLAN_CONNECT_STRAVA;
}

export const FILLED_CHECK_STRAVA = "Filled from Strava. Check it before you save.";
export const FILLED_CHECK_INTERVALS = "Filled from Intervals.icu. Check it before you save.";
export const FILLED_CONFIRM_STRAVA = "Filled from Strava. Confirm these reps before they set a mark.";
export const FILLED_CONFIRM_INTERVALS = "Filled from Intervals.icu. Confirm these reps before they set a mark.";

export function filledCheckLine(showIntervals: boolean): string {
  return showIntervals ? FILLED_CHECK_INTERVALS : FILLED_CHECK_STRAVA;
}

export function filledConfirmLine(showIntervals: boolean): string {
  return showIntervals ? FILLED_CONFIRM_INTERVALS : FILLED_CONFIRM_STRAVA;
}

export const THIN_STRAVA = "Connect Strava, or log the hard day, so next week's note can talk about trending.";
export const THIN_INTERVALS = "Connect Intervals.icu, or log the hard day, so next week's note can talk about trending.";

export const ACTIVITY_PAGE_STRAVA = "Activity is the runs Strava brought in for this season. Opening the page syncs newer ones.";
export const ACTIVITY_PAGE_INTERVALS = "Activity is the runs Intervals.icu brought in for this season. Opening the page syncs newer ones.";

export const ACTIVITY_BULLET_STRAVA = "Activity shows Strava runs, distance, and heart rate. Opening the page syncs newer runs.";
export const ACTIVITY_BULLET_INTERVALS = "Activity shows Intervals.icu runs, distance, and heart rate. Opening the page syncs newer runs.";

export const SETTINGS_MEANING_STRAVA = "Settings holds your name, pace units, heart rate, and Strava. The danger zone clears the plan or the account.";
export const SETTINGS_MEANING_INTERVALS = "Settings holds your name, pace units, heart rate, and Intervals.icu. The danger zone clears the plan or the account.";

export const SETTINGS_BULLET_STRAVA = "Settings holds your name, time zone, pace units, and Strava. The danger zone clears marks, the plan, or the account.";
export const SETTINGS_BULLET_INTERVALS = "Settings holds your name, time zone, pace units, and Intervals.icu. The danger zone clears marks, the plan, or the account.";

export const INTRO_MEANING_STRAVA = "The intro points you to Start, Strava, and Plan. Done and Skip both save that you have seen it.";
export const INTRO_MEANING_INTERVALS = "The intro points you to Start, Intervals.icu, and Plan. Done and Skip both save that you have seen it.";

export const GUIDE_CONNECT_STRAVA = "Connect Strava on Home or in Settings. Strava is the only place runs are imported from, and those runs are only visible to you.";
export const GUIDE_CONNECT_INTERVALS = "Connect Intervals.icu on Home or in Settings. Intervals.icu brings the runs in, and those runs are only visible to you.";

export const MARK_LAPS_STRAVA = "Not hitting wins when more than one mark applies, then smashing. A matched run sets a mark after the runner confirms the reps. Unconfirmed Strava laps do not. Later weeks are what change.";
export const MARK_LAPS_INTERVALS = "Not hitting wins when more than one mark applies, then smashing. A matched run sets a mark after the runner confirms the reps. Unconfirmed Intervals.icu laps do not. Later weeks are what change.";

const OPEN_LINES: Readonly<Record<string, string>> = {
  [PLAN_CONNECT_STRAVA.label]: PLAN_CONNECT_INTERVALS.label,
  [PLAN_CONNECT_STRAVA.note]: PLAN_CONNECT_INTERVALS.note,
  [FILLED_CHECK_STRAVA]: FILLED_CHECK_INTERVALS,
  [FILLED_CONFIRM_STRAVA]: FILLED_CONFIRM_INTERVALS,
  [THIN_STRAVA]: THIN_INTERVALS,
  [ACTIVITY_PAGE_STRAVA]: ACTIVITY_PAGE_INTERVALS,
  [ACTIVITY_BULLET_STRAVA]: ACTIVITY_BULLET_INTERVALS,
  [SETTINGS_MEANING_STRAVA]: SETTINGS_MEANING_INTERVALS,
  [SETTINGS_BULLET_STRAVA]: SETTINGS_BULLET_INTERVALS,
  [INTRO_MEANING_STRAVA]: INTRO_MEANING_INTERVALS,
  [GUIDE_CONNECT_STRAVA]: GUIDE_CONNECT_INTERVALS,
  [MARK_LAPS_STRAVA]: MARK_LAPS_INTERVALS,
};

/** One sentence. A closed guard returns it unchanged. An open guard names Intervals.icu. */
export function sourceSentence(sentence: string, showIntervals: boolean): string {
  if (!showIntervals) return sentence;
  return OPEN_LINES[sentence] ?? sentence;
}

/** The Activity sync line. A closed guard keeps it. An open guard names the Strava pull. */
export function namedSyncLine(line: string, showIntervals: boolean): string {
  if (!showIntervals || !line) return line;
  return `${line} from Strava`;
}
