/** Watch ranking and the checklist for each brand.

The PDF pages for the ranking and the checklists are not in the repo.
This table keeps the six INT-14 tiles in that order, then Pixel Watch and Fitbit.
*/

import { INTERVALS_EMPTY } from "./activity-source.ts";

export type WatchPath = "connect" | "bridge" | "upload";

export type WatchStepLine = {
  id: string;
  text: string;
};

export type WatchBrand = {
  id: string;
  label: string;
  /** 1 is the first tile. The PDF ranking is not in the repo. */
  rank: number;
  path: WatchPath;
  steps: readonly WatchStepLine[];
};

const RIO_LINE: WatchStepLine = { id: "rio", text: INTERVALS_EMPTY.rest };

function direct(id: string, label: string, rank: number): WatchBrand {
  return {
    id,
    label,
    rank,
    path: "connect",
    steps: [{ id: "brand", text: `Connect ${label} to Intervals.icu.` }, RIO_LINE],
  };
}

function unconfirmed(id: string, label: string, rank: number): WatchBrand {
  return {
    id,
    label,
    rank,
    path: "upload",
    steps: [
      { id: "status", text: `${label} is not confirmed yet.` },
      { id: "file", text: "Upload the activity file." },
    ],
  };
}

export const WATCH_BRANDS: readonly WatchBrand[] = [
  direct("garmin", "Garmin", 1),
  direct("coros", "COROS", 2),
  direct("polar", "Polar", 3),
  direct("suunto", "Suunto", 4),
  {
    id: "apple",
    label: "Apple Watch",
    rank: 5,
    path: "bridge",
    steps: [
      {
        id: "companion",
        text: "Use Intervals Companion first. It sends Apple Watch runs to Intervals.icu.",
      },
      { id: "healthfit", text: "HealthFit can send them too." },
    ],
  },
  direct("wahoo", "Wahoo", 6),
  unconfirmed("pixel", "Pixel Watch", 7),
  unconfirmed("fitbit", "Fitbit", 8),
];

/** Upload brands do not start the Intervals handoff. Every other brand does, from the checklist. */
export function checklistAction(brand: WatchBrand): "connect" | "upload" {
  return brand.path === "upload" ? "upload" : "connect";
}
