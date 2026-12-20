/** D-IC5. The only Intervals.icu scope RIO requests. */

export const INTERVALS_SCOPE = "ACTIVITY:READ";

/**
 * Permission wording. The privacy page, the terms, and Settings use this
 * sentence, so the words match the scope. The same sentence is in
 * ui/intervals_permission.py.
 */
export const INTERVALS_PERMISSION =
  "When you connect Intervals.icu, RIO asks only for ACTIVITY:READ. That permission is read access to your completed activities. RIO does not ask to write activities, and it does not ask for wellness, calendar, chats, the workout library, or settings.";

/** Same permission, in plain English, for the privacy policy and the terms. */
export const LEGAL_INTERVALS_PERMISSION =
  "When you connect Intervals.icu, RIO asks only for read-only access to your completed activities. RIO does not ask to write activities, and it does not ask for wellness, calendar, chats, the workout library, or settings.";

export const INTERVALS_DISCONNECT =
  "When Intervals.icu is connected, Disconnect in Settings, under Intervals.icu, deletes the stored token and the activities RIO kept from that read. Delete my account removes them with the account when those records are present. You can also revoke RIO on the Intervals.icu settings page, under Apps.";

export const INTERVALS_NOT_OFFERED =
  "Connect Intervals.icu is shown in Settings only when that connection is turned on. Until then, Settings does not offer Connect.";
