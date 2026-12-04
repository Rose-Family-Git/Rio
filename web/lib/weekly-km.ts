/** Current weekly distance from Start, stored as kilometers. */

import type { DistanceUnits } from "./usual-long";

export const WEEKLY_KM_LABEL = "Current weekly distance";
export const WEEKLY_KM_HELP =
  "How far you run in a week right now. Week 1 stays within 10% of this. After that, total weekly distance rises by at most 10%.";

const MILE_KM = 1.609344;

export function weeklyKmError(units: DistanceUnits): string {
  return units === "km"
    ? "Enter a weekly distance between 1 and 200 km."
    : "Enter a weekly distance between 1 and 124 mi.";
}

export function weeklyKmPlaceholder(units: DistanceUnits): string {
  return units === "km" ? "30" : "20";
}

/** Blank is unset. A bad distance is an error. Otherwise kilometers, one decimal. */
export function parseWeeklyKm(text: string, units: DistanceUnits): number | { error: string } | null {
  const trimmed = text.trim();
  if (!trimmed) return null;
  const message = weeklyKmError(units);
  if (!/^\d{1,3}(\.\d)?$/.test(trimmed)) return { error: message };
  const value = Number(trimmed);
  if (units === "km") {
    if (value < 1 || value > 200) return { error: message };
    return value;
  }
  if (value < 1 || value > 124) return { error: message };
  const km = Math.round(value * MILE_KM * 10) / 10;
  if (km < 1 || km > 200) return { error: message };
  return km;
}
