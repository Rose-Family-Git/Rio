/** The first watch tiles. INT-15 replaces this list with the full brand table. */

export type WatchBrand = {
  id: string;
  label: string;
};

export const WATCH_BRANDS: readonly WatchBrand[] = [
  { id: "garmin", label: "Garmin" },
  { id: "coros", label: "COROS" },
  { id: "polar", label: "Polar" },
  { id: "suunto", label: "Suunto" },
  { id: "apple", label: "Apple Watch" },
  { id: "wahoo", label: "Wahoo" },
];
