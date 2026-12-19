/** Which connect option Settings and empty states lead with. */

export const INTERVALS_CONNECT = "Connect Intervals.icu";
export const INTERVALS_CONNECTED = "Connected.";

export const INTERVALS_EMPTY = {
  label: "Intervals.icu isn't connected",
  lead: "No runs yet.",
  rest: "Connect Intervals.icu and your runs will show up here, matched to your plan.",
  link: "Connect Intervals.icu in Settings",
} as const;

export const LOG_EMPTY = {
  label: "No runs yet",
  lead: "No runs yet.",
  rest: "Log a run on Activity, or upload a file in Settings.",
  link: "Open Settings",
} as const;

export const INTRO_LOG: readonly [string, string] = [
  "Log your runs",
  "On Activity, log a run, or upload a file in Settings.",
];

export const INTRO_INTERVALS: readonly [string, string] = [
  "Connect Intervals.icu",
  "In Settings, connect Intervals.icu so your runs show up.",
];

export type IntervalsProbe =
  | { configured: false }
  | { configured: true; connected: boolean; problem: string };

export type ActivitySource = {
  primary: "none" | "intervals";
  showIntervals: boolean;
  offerStravaConnect: boolean;
};

/** A closed probe shows no hub. An open probe leads with Intervals.icu. */
export function activitySource(probe: IntervalsProbe): ActivitySource {
  if (!probe.configured) {
    return { primary: "none", showIntervals: false, offerStravaConnect: false };
  }
  return { primary: "intervals", showIntervals: true, offerStravaConnect: false };
}

export function introStep(showIntervals: boolean): readonly [string, string] {
  return showIntervals ? INTRO_INTERVALS : INTRO_LOG;
}

/** Drop a line that tells a new runner to connect Strava. Other lines stay. */
export function withoutStravaPrompt<T extends string>(lines: readonly T[], showIntervals: boolean): T[] {
  void showIntervals;
  return lines.filter((line) => !line.startsWith("Connect Strava"));
}

/** Plan's missing-connection card. */
export const PLAN_CONNECT_LOG = {
  label: LOG_EMPTY.label,
  note: "Log a run on Activity, or upload a file in Settings, to see your runs here.",
} as const;

export const PLAN_CONNECT_INTERVALS = {
  label: INTERVALS_EMPTY.label,
  note: "Connect Intervals.icu in Settings to see your runs here.",
} as const;

export function planConnectCard(showIntervals: boolean): { label: string; note: string } {
  return showIntervals ? PLAN_CONNECT_INTERVALS : PLAN_CONNECT_LOG;
}

export const FILLED_CHECK_LOG = "Filled from a stored run. Check it before you save.";
export const FILLED_CHECK_INTERVALS = "Filled from Intervals.icu. Check it before you save.";
export const FILLED_CONFIRM_LOG = "Filled from a stored run. Confirm these reps before they set a mark.";
export const FILLED_CONFIRM_INTERVALS = "Filled from Intervals.icu. Confirm these reps before they set a mark.";

export function filledCheckLine(showIntervals: boolean): string {
  return showIntervals ? FILLED_CHECK_INTERVALS : FILLED_CHECK_LOG;
}

export function filledConfirmLine(showIntervals: boolean): string {
  return showIntervals ? FILLED_CONFIRM_INTERVALS : FILLED_CONFIRM_LOG;
}

export const THIN_LOG = "Log the hard day so next week's note can talk about trending.";
export const THIN_INTERVALS = "Connect Intervals.icu, or log the hard day, so next week's note can talk about trending.";

export const ACTIVITY_PAGE_LOG = "Activity is the runs you logged, uploaded, or confirmed for this season.";
export const ACTIVITY_PAGE_INTERVALS = "Activity is the runs Intervals.icu brought in for this season. Opening the page syncs newer ones.";

export const ACTIVITY_BULLET_LOG = "Activity shows logged, uploaded, and confirmed runs, distance, and heart rate.";
export const ACTIVITY_BULLET_INTERVALS = "Activity shows Intervals.icu runs, distance, and heart rate. Opening the page syncs newer runs.";

export const SETTINGS_MEANING_LOG = "Settings holds your name, pace units, and heart rate. The danger zone clears the plan or the account.";
export const SETTINGS_MEANING_INTERVALS = "Settings holds your name, pace units, heart rate, and Intervals.icu. The danger zone clears the plan or the account.";

export const SETTINGS_BULLET_LOG = "Settings holds your name, time zone, and pace units. The danger zone clears marks, the plan, or the account.";
export const SETTINGS_BULLET_INTERVALS = "Settings holds your name, time zone, pace units, and Intervals.icu. The danger zone clears marks, the plan, or the account.";

export const INTRO_MEANING_LOG = "The intro points you to Start, logging, and Plan. Done and Skip both save that you have seen it.";
export const INTRO_MEANING_INTERVALS = "The intro points you to Start, Intervals.icu, and Plan. Done and Skip both save that you have seen it.";

export const GUIDE_CONNECT_LOG = "Log a run on Activity, or upload a file in Settings. Those runs are only visible to you.";
export const GUIDE_CONNECT_INTERVALS = "Connect Intervals.icu on Home or in Settings. Intervals.icu brings the runs in, and those runs are only visible to you.";

export const MARK_LAPS_LOG = "Not hitting wins when more than one mark applies, then smashing. A matched run sets a mark after the runner confirms the reps. Unconfirmed imported laps do not. Later weeks are what change.";
export const MARK_LAPS_INTERVALS = "Not hitting wins when more than one mark applies, then smashing. A matched run sets a mark after the runner confirms the reps. Unconfirmed Intervals.icu laps do not. Later weeks are what change.";

const OPEN_LINES: Readonly<Record<string, string>> = {
  [PLAN_CONNECT_LOG.label]: PLAN_CONNECT_INTERVALS.label,
  [PLAN_CONNECT_LOG.note]: PLAN_CONNECT_INTERVALS.note,
  [FILLED_CHECK_LOG]: FILLED_CHECK_INTERVALS,
  [FILLED_CONFIRM_LOG]: FILLED_CONFIRM_INTERVALS,
  [THIN_LOG]: THIN_INTERVALS,
  [ACTIVITY_PAGE_LOG]: ACTIVITY_PAGE_INTERVALS,
  [ACTIVITY_BULLET_LOG]: ACTIVITY_BULLET_INTERVALS,
  [SETTINGS_MEANING_LOG]: SETTINGS_MEANING_INTERVALS,
  [SETTINGS_BULLET_LOG]: SETTINGS_BULLET_INTERVALS,
  [INTRO_MEANING_LOG]: INTRO_MEANING_INTERVALS,
  [GUIDE_CONNECT_LOG]: GUIDE_CONNECT_INTERVALS,
  [MARK_LAPS_LOG]: MARK_LAPS_INTERVALS,
};

/** One sentence. A closed guard returns it unchanged. An open guard names Intervals.icu. */
export function sourceSentence(sentence: string, showIntervals: boolean): string {
  if (!showIntervals) return sentence;
  return OPEN_LINES[sentence] ?? sentence;
}

/** The Activity sync line. */
export function namedSyncLine(line: string, showIntervals: boolean): string {
  void showIntervals;
  return line;
}
