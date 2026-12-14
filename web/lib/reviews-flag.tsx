"use client";

import { createContext, useContext, type ReactNode } from "react";

const ReviewsFlagContext = createContext(true);

/** The server layout passes REVIEWS_ENABLED. Unset stays on. */
export function ReviewsFlagProvider({ enabled, children }: { enabled: boolean; children: ReactNode }) {
  return <ReviewsFlagContext.Provider value={enabled}>{children}</ReviewsFlagContext.Provider>;
}

export function useReviewsEnabled(): boolean {
  return useContext(ReviewsFlagContext);
}
