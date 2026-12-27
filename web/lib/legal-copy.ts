import { ONE_MESSAGE } from "./product-message.ts";

/** Privacy policy and terms. The sentences describe this codebase.
 *
 * The operator, legal contact, governing law, and age line are filled in.
 * Do not add a company, a mailing address, a named court, or a developer name.
 * Do not add a section about model notes.
 */

import { ANALYTICS_PRIVACY_SENTENCE } from "./analytics.ts";
import { GOOGLE_PRIVACY_SENTENCE } from "./google-auth.ts";
import { INTERVALS_DISCONNECT, INTERVALS_NOT_OFFERED, LEGAL_INTERVALS_PERMISSION } from "./intervals-permission.ts";
import { KEEP_REVIEW_LABEL, KEEP_REVIEW_NOTE } from "./review-privacy.ts";

export const LEGAL_UPDATED = "December 19, 2026";
export const LEGAL_VERSION = "2026-12-v1";

export type LegalBlock =
  | { kind: "p"; text: string }
  | { kind: "ul"; items: string[] };

export type LegalSection = {
  id: string;
  title: string;
  blocks: LegalBlock[];
};

export type LegalPage = {
  path: "/privacy" | "/terms";
  title: string;
  description: string;
  sections: LegalSection[];
};

export const PRIVACY: LegalPage = {
  path: "/privacy",
  title: "Privacy policy",
  description:
    "What RIO stores: your account, a public username, one review, training you enter, uploaded and Intervals.icu activities, and the session cookie.",
  sections: [
    {
      id: "what-this-is",
      title: "What this page is",
      blocks: [
        {
          kind: "ul",
          items: [
            `RIO is ${ONE_MESSAGE}.`,
            "RIO stores your account, your plan, the workouts you log, runs from a file you upload (.fit, .tcx, or .gpx), and Intervals.icu activities if you connect them.",
            "RIO no longer connects to Strava. The stored Strava tables are removed. Runs come from a log you type, a file you upload, or Intervals.icu. Connecting Intervals.icu, when that connection is turned on, uses read-only access to your completed activities.",
            GOOGLE_PRIVACY_SENTENCE,
            "Vercel and Render keep hosting request logs, including IP addresses, for the public site and the API.",
          ],
        },
        {
          kind: "p",
          text: `RIO (Runner Intelligence Owned) is ${ONE_MESSAGE}. This page says what the public site at riorunning.com stores.`,
        },
        {
          kind: "p",
          text: "The operator is Chase Rose, an individual. The legal and privacy contact is riorunning.app@gmail.com.",
        },
        {
          kind: "p",
          text: "The governing law chosen here is the law of the State of California.",
        },
        {
          kind: "p",
          text: "RIO is not directed to children under 13. If RIO learns that a user is under 13, the account will be deleted on request.",
        },
        {
          kind: "ul",
          items: [
            "Rio gives training guidance. It is not medical advice.",
            "Rio is for people 13 and older.",
            "Rio does not sell or share your data, and shows no ads.",
            "Heart-rate details from your watch are saved only if you turn that on separately.",
            "You can delete your account and data from Settings.",
          ],
        },
      ],
    },
    {
      id: "account",
      title: "Account",
      blocks: [
        {
          kind: "p",
          text: "Create account asks for a name (up to 40 characters), an email address, and a password of 8 to 128 characters. Continue with Google is on those screens only when Google sign-in is turned on for that deploy. Until then the button is not shown. Google sign-in receives the email and the name from Google and opens the same account. The signup form does not ask for a birth date, a phone number, or a payment card. The app does not take payment.",
        },
        {
          kind: "p",
          text: "On the public site the account is created with our account provider. Our account provider sends a confirmation link that opens /confirm on this site. Password reset mail opens /update-password. Changing the email sends a confirmation link and keeps the old address until that link is opened. Our account provider stores the password. The training tables do not.",
        },
        {
          kind: "p",
          text: "The profile row stores the email and the display name. Settings can also store a preferred name, a time zone from a fixed list, pace units (per mile or per kilometer), a date format, compact mode, whether the next season starts today or next Sunday, whether to ask before a timed run changes later weeks, an easy pace, and whether workouts are finished with Done instead of splits. Those preferences are saved on the auth user's metadata. Heart rate settings store a resting heart rate, a max heart rate, whether a heart rate monitor is used, and any zone boundaries the runner edits. Those values are kept with your heart-rate settings and are readable only by that athlete.",
        },
        {
          kind: "p",
          text: "A copy of the app run without our account provider keeps the account in a file on that computer. That mode does not offer password-reset email. The public site uses the hosted account.",
        },
      ],
    },
    {
      id: "heart-rate-details",
      title: "Heart-rate details",
      blocks: [
        {
          kind: "p",
          text: "Heart-rate details from your watch are saved only if you turn that on separately. The Terms checkbox does not turn this on. Save detailed heart-rate data starts off.",
        },
        {
          kind: "p",
          text: "When it is on, RIO can save second-by-second heart rate from your watch runs and your resting heart-rate history, so it can show time in zone, drift and trend hints. Second-by-second data is kept for 90 days. Resting heart-rate history lasts until you delete it.",
        },
        {
          kind: "p",
          text: "You can turn this off and delete it any time from Heart rate or Settings, Privacy. Delete my HR data removes the saved details and resting history. Your zones stay. Coaches do not see heart-rate details.",
        },
      ],
    },
    {
      id: "username",
      title: "Public username",
      blocks: [
        {
          kind: "p",
          text: "A public username is separate from the name on the account. You choose it while signed in. It is 1 to 40 letters and digits, with at least one letter. The public review shows that username. The name on the account, the email, and the account id are not shown on the public review page. A different username is refused until 30 days after the last change. The first save is not a change. Deleting the account removes the username, and another account can use that handle. Reset plan and deleting one season leave the username in place.",
        },
      ],
    },
    {
      id: "training",
      title: "Training you enter",
      blocks: [
        {
          kind: "p",
          text: "The only scored event in this version is the 800 meters. Starting a season stores the current 800 time, the start date, the goal 800 time, and the goal date, plus the generated plan. Logging a day stores the workout template and the rep times you type, or a Done mark when you are not using a watch. A season note, when one is saved, is stored with that season.",
        },
        {
          kind: "p",
          text: "Stretching stores the routine id and the date you mark Done. The exercise text stays in the app, not in the database. A sore spot stores the body region, a severity of mild, moderate, or sharp, the day it started, the check-in date, and whether you cleared it. Injury prevention stores the areas you mark as rebuilding, the level and the date that level started, and the days you mark done. Core stores the date you mark that day’s circuit done. Foam rolling stores the date you mark that day’s routine done. An easy day can store a bike instead: the day, the minutes, the distance, and an optional average heart rate. That exercise text stays in the app.",
        },
        {
          kind: "p",
          text: "Settings can export the current season as JSON. That file downloads to your computer. The app does not compute a goal probability or a readiness score.",
        },
      ],
    },
    {
      id: "strava",
      title: "Strava",
      blocks: [
        {
          kind: "p",
          text: "RIO no longer connects to Strava. There is no Strava connect, sync, or disconnect in the app. Runs come from a log you type, a file you upload (.fit, .tcx, or .gpx), or Intervals.icu when that connection is on.",
        },
        {
          kind: "p",
          text: "The stored Strava tables are removed. A leftover plan or result row marked Strava still does not count toward a mark, a recap, a chart, or a total unless you confirmed it. A coach does not see a Strava-derived value.",
        },
        {
          kind: "p",
          text: "If a watch sends runs to Strava, and Strava sends them to Intervals.icu, Rio does not get those runs.",
        },
      ],
    },
    {
      id: "intervals",
      title: "Intervals.icu",
      blocks: [
        { kind: "p", text: LEGAL_INTERVALS_PERMISSION },
        {
          kind: "p",
          text: "RIO reads those activities so your runs can be shown with your plan. A run from this read is visible only to you. It counts only after you confirm it. The read does not by itself change a mark.",
        },
        {
          kind: "p",
          text: "What RIO keeps from that read is stored with your account by our account provider. Row level security limits those rows to you. The token is stored where the signed-in account cannot read it. RIO keeps the device name when it is sent. A run from a Garmin device is shown as Garmin, and as Garmin plus the device model when the model is known. The label sits with the run.",
        },
        {
          kind: "p",
          text: "Those activities and that token stay until you disconnect Intervals.icu or delete the account.",
        },
        { kind: "p", text: INTERVALS_DISCONNECT },
        { kind: "p", text: INTERVALS_NOT_OFFERED },
      ],
    },
    {
      id: "teams",
      title: "Teams",
      blocks: [
        {
          kind: "p",
          text: "Teams is optional. A team link is stored only when you and the coach both confirm that you are 18 or older. The signup form still does not ask for a birth date. An account that is not on a team follows the age line above.",
        },
        {
          kind: "p",
          text: "Signup leaves the role athlete. The operator sets the coach role by hand from the admin account. You cannot grant that role to yourself. The admin account is a separate gate from the coach role.",
        },
        {
          kind: "p",
          text: "A coach you are linked with can see your display name, the team link, the plan sessions (the date, the weekday, the workout, the reason codes, and the target), a result you typed and the rules mark on that day, a week mark that came from those typed results, and the exercises, races, events, and workouts that coach placed. A change to the main race stays a proposal until you accept it. Any other race or event is stored when the coach places it.",
        },
        {
          kind: "p",
          text: "Heart rate, injury areas, injury completions, and sore spots stay off that view unless you turn that share on. Those toggles start off. The plan and the results you typed start on. The plan stays on while you are a member. You can leave the team. The coach can remove you from the team. That drops the link. The account and the plan stay.",
        },
        {
          kind: "p",
          text: "Strava-derived values are not shown to a coach. That includes a completion, a recap, a chart, or a total that came from a Strava run, and a bike row a Strava ride filled. Your own screens are unchanged.",
        },
        {
          kind: "p",
          text: "A coach can place a prescribed exercise, a race or an event, or a workout that is already on the menu. None of those changes a mark. Marks stay the rules marks already stored. The coach view does not show a goal probability or a readiness score.",
        },
        {
          kind: "p",
          text: "Joining stores the team link, the share toggles, and the time you confirmed you are 18. The join code is not stored. A hash of that code is kept until the code expires or is replaced. A join, a share change, a leave, and a removal are stored as the reason for that change. Deleting the account removes a team link that points at that account.",
        },
      ],
    },
    {
      id: "storage",
      title: "Where it is stored",
      blocks: [
        {
          kind: "p",
          text: "The public site stores accounts and training rows with our account provider (sign-in and the database). Row level security limits each signed-in athlete to their own rows. Session rows are not readable by the signed-in account. The stored Strava tables are removed. An Intervals.icu token and the activities kept from read-only access to your completed activities, when that connection is on, are stored the same way and are not shown to another athlete.",
        },
        {
          kind: "p",
          text: "What is stored: the profile (email, display name, role, and when the account was created), the public username, one review (the text and an optional self-reported 800), the 800 meter goal, the plan and the logged days, season notes, stretch completions, sore spots, injury-prevention areas and the days those exercises were marked done, core done marks, foam-rolling done marks, runs parsed from uploaded activity files, and the session. When Intervals.icu is connected, that token and those activities are stored too, including a device name when one is sent.",
        },
      ],
    },
    {
      id: "cookie",
      title: "Cookie and browser storage",
      blocks: [
        {
          kind: "p",
          text: "Signing in sets one cookie, rio_hosted. The value is an opaque id that starts with rio1. It is HttpOnly, Secure, and SameSite=Lax, on path /, with no Domain attribute, so it stays on the host you opened. It lasts for the rest of 24 hours from sign-in. Refreshing the session does not extend that 24 hours. The cookie does not contain the access token or refresh token from our account provider.",
        },
        {
          kind: "p",
          text: "Those tokens stay on the server, keyed by a hash of the cookie id. The stored session holds the access token, refresh token, user id, email, display name, and the time the session started. Only a privileged server role can read it. Sign out deletes the session and clears the cookie.",
        },
        {
          kind: "p",
          text: "The pages use sessionStorage for interface state: whether the splash was already shown, which page last played its entrance, and the plan view you picked. The account is not stored in localStorage. Settings, under Danger zone, has Clear local data. That clears localStorage and sessionStorage in that browser and signs you out. It does not delete the account on the server. It also leaves the public username and the review on the server.",
        },
        {
          kind: "p",
          text: ANALYTICS_PRIVACY_SENTENCE,
        },
      ],
    },
    {
      id: "reviews",
      title: "Reviews",
      blocks: [
        {
          kind: "p",
          text: "You can post one review while signed in. The review is the text you write, up to 500 characters, and an optional 800 meter time. That time is labeled self-reported. It is not a pace mark and it does not change the 800 on your profile. The public page shows the username, the text, the date, and that self-reported 800 when the review was posted. A review that is held is not on that page. Your email, the name on the account, the plan, and heart rate are not stored on the review.",
        },
        {
          kind: "p",
          text: "You can delete that review and keep the account. The review leaves the public page. Reset plan and deleting one season leave the review in place.",
        },
      ],
    },
    {
      id: "delete",
      title: "Deleting a season or the account",
      blocks: [
        {
          kind: "p",
          text: "Past seasons, under More, can delete one season, including the season you are training on. You confirm on that page. The delete removes that season's plan, its season-state row, and logged results tied to that season. It does not delete the account, the Intervals.icu activities, the uploaded runs, or the stretch rows. The page says the delete cannot be undone.",
        },
        {
          kind: "p",
          text: "Settings, Danger zone, Reset plan removes stored seasons: plans, logged results, and season state. The account stays. It does not, by itself, delete Intervals.icu activities or uploaded runs. You confirm with a checkbox. The page says reset removes stored seasons and the account stays.",
        },
        {
          kind: "p",
          text: "Settings, Danger zone, Delete my account asks you to check “I understand this permanently deletes my season and runs”. On the hosted site that checkbox is the confirmation. A local file account also asks for the email and the password. The server then deletes the session rows, the logged results, the plans, the goal row, and the profile, and then deletes the account with our account provider. Rows that reference the profile are removed with it, including Intervals.icu tokens and activities, uploaded runs, stretch completions, sore spots, injury-prevention areas and done marks, core done marks, foam-rolling done marks, and season state, where those records are present. The stored Strava tables are already removed. The public username is removed with the account.",
        },
        {
          kind: "p",
          text: `${KEEP_REVIEW_LABEL} sits on that same delete. The box starts unchecked. ${KEEP_REVIEW_NOTE} The kept text has no account attached to it.`,
        },
        {
          kind: "p",
          text: "After a successful delete, the app signs you out and opens the sign-in screen. It does not send an email that the delete finished. There is no undelete in the app.",
        },
      ],
    },
  ],
};

export const TERMS: LegalPage = {
  path: "/terms",
  title: "Terms",
  description:
    "What RIO does, how the account and a public review work, and how a season or the account is deleted.",
  sections: [
    {
      id: "what-this-is",
      title: "What this page is",
      blocks: [
        {
          kind: "p",
          text: `These are the terms for RIO, ${ONE_MESSAGE}, at riorunning.com. They describe the product as it works today. Using the site does not make it a contract.`,
        },
        {
          kind: "p",
          text: "The operator is Chase Rose, an individual. The legal and privacy contact is riorunning.app@gmail.com. Users must be at least 13. The governing law chosen here is the law of the State of California. No price, warranty, liability cap, or refund rule is decided here. The app does not ask for a birth date and does not block signup by age.",
        },
      ],
    },
    {
      id: "service",
      title: "The product",
      blocks: [
        {
          kind: "p",
          text: "You create an account, enter an 800 meter time you can run now, a start date, a goal time, and a race date. The app builds a plan from rules. You log workouts. You can upload a run file or connect Intervals.icu when that connection is on. RIO no longer connects to Strava. The only scored event in this version is the 800 meters.",
        },
        {
          kind: "p",
          text: "The plan is not a prediction of your race. The app does not show a goal probability or a readiness score. It is not a medical device. Injury-prevention exercises, core circuits, and foam rolling say they are not medical advice, and to see a professional if it hurts.",
        },
        {
          kind: "ul",
          items: [
            "Rio gives training guidance. It is not medical advice.",
            "Rio is for people 13 and older.",
            "Rio does not sell or share your data, and shows no ads.",
            "Heart-rate details from your watch are saved only if you turn that on separately.",
            "You can delete your account and data from Settings.",
          ],
        },
      ],
    },
    {
      id: "account",
      title: "The account",
      blocks: [
        {
          kind: "p",
          text: "Create account asks for a name, an email, and a password of 8 to 128 characters. On the public site, our account provider sends a confirmation email when the project requires one. You sign in with that email and password. A session lasts 24 hours from sign-in, then you sign in again. Sign out clears the session.",
        },
        {
          kind: "p",
          text: "Continue with Google is shown only when Google sign-in is turned on. A new Google account follows the same first-run screens as an email account. The app does not collect a payment.",
        },
      ],
    },
    {
      id: "teams",
      title: "Teams",
      blocks: [
        {
          kind: "p",
          text: "Teams is optional. A team link exists only when you and the coach both confirm that you are 18 or older. The signup form still does not ask for a birth date and does not block signup by age. An account that is not on a team follows the 13-and-up line on this page.",
        },
        {
          kind: "p",
          text: "The operator sets the coach role by hand. Signup leaves the role athlete. You cannot set that role yourself.",
        },
        {
          kind: "p",
          text: "What a linked coach can see, and what stays off that view, is in the privacy policy. Strava data is not part of that view. Heart rate, injury areas, injury completions, and sore spots stay off unless you turn that share on. That share starts off. The plan and the results you typed start on.",
        },
        {
          kind: "p",
          text: "A coach may place a prescribed exercise, a race or an event, or a workout already on the menu, and may remove you from the team. A change to the main race waits until you accept it. Removing you drops the link and leaves the account and the plan. A coach exercise does not change a mark. The app does not show a goal probability or a readiness score on that view.",
        },
        {
          kind: "p",
          text: "Using Teams does not make these terms a contract.",
        },
      ],
    },
    {
      id: "data",
      title: "Your training data",
      blocks: [
        {
          kind: "p",
          text: "What is stored, including the Intervals.icu permission for read-only access to your completed activities, is described in the privacy policy. Other athletes are not given your rows. A coach you have linked with can see only the team fields the privacy policy lists. You can export a season as JSON from Settings.",
        },
        {
          kind: "p",
          text: "You can delete one season from Past seasons, including the season you are training on. Reset plan, in Settings, removes stored seasons and leaves the account. Delete my account, in Settings, removes the account as the privacy policy describes, then the app returns you to sign-in.",
        },
        {
          kind: "p",
          text: "A signed-in account can post one public review. The page shows the public username and an optional 800 labeled self-reported. That time is not a pace mark. Delete my account removes the review unless Keep my review is checked. The privacy policy says what that check keeps and what it removes.",
        },
      ],
    },
    {
      id: "strava",
      title: "Strava",
      blocks: [
        {
          kind: "p",
          text: "RIO no longer connects to Strava. The stored Strava tables are removed. Strava's terms and privacy policy still apply to a Strava account you hold. This page does not change them. A coach does not see a Strava-derived value.",
        },
      ],
    },
    {
      id: "intervals",
      title: "Intervals.icu",
      blocks: [
        {
          kind: "p",
          text: `${LEGAL_INTERVALS_PERMISSION} ${INTERVALS_NOT_OFFERED} What is stored, how long it stays, and how to disconnect and delete it are in the privacy policy. Intervals.icu's own terms apply to that account.`,
        },
      ],
    },
    {
      id: "rules",
      title: "Using Rio",
      blocks: [
        {
          kind: "ul",
          items: [
            "Rio is free while it is in beta. There are no paid plans and Rio does not take payment.",
            "Rio gives training guidance. It is not medical advice.",
            "Rio is for people 13 and older.",
            "You can stop using Rio and delete your account at any time from Settings.",
          ],
        },
      ],
    },
  ],
};

export function legalPlainText(page: LegalPage): string {
  const parts = [page.title];
  for (const section of page.sections) {
    parts.push(section.title);
    for (const block of section.blocks) {
      if (block.kind === "p") parts.push(block.text);
      else parts.push(...block.items);
    }
  }
  return parts.join("\n");
}
