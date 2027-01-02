"use client";

import { useEffect, useRef, useState } from "react";

/** Doherty threshold. The skeleton is the response when the page is not ready inside this. */
export const DOHERTY_MS = 400;

/** No grey skeleton or loading wait may stay longer than this. */
export const SKELETON_MAX_MS = 8_000;

/** Calm wake hint while a Render cold start is still in flight. */
export const AUTH_WAKE_HINT_MS = 4_000;

/** Hard ceiling for sign-in and the session probe. Aligned with the API timeout. */
export const AUTH_HARD_TIMEOUT_MS = 45_000;

export const AUTH_WAKE_HINT = "Still signing in — the server may be waking up.";
export const AUTH_WAKE_PAGE = "Waking the server — this can take a few seconds.";

/**
 * When `active` stays true for `ms`, call `onExpire` once.
 * Clearing `active` (ready or error) cancels the timer.
 */
export function useLoadDeadline(active: boolean, onExpire: () => void, ms: number = SKELETON_MAX_MS): void {
  useEffect(() => {
    if (!active) return;
    const timer = window.setTimeout(onExpire, ms);
    return () => window.clearTimeout(timer);
  }, [active, onExpire, ms]);
}

/**
 * Hard ceiling from mount. Re-renders and later session re-reads do not restart it.
 * `onExpire` is read from a ref so a new callback identity does not reset the timer.
 */
export function useMountDeadline(onExpire: () => void, ms: number = SKELETON_MAX_MS): void {
  const expireRef = useRef(onExpire);
  useEffect(() => {
    expireRef.current = onExpire;
  }, [onExpire]);
  useEffect(() => {
    const timer = window.setTimeout(() => expireRef.current(), ms);
    return () => window.clearTimeout(timer);
  }, [ms]);
}

/** True after `ms` while `active` stays true. */
export function useSlowFlag(active: boolean, ms: number): boolean {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!active) return;
    const timer = window.setTimeout(() => setSlow(true), ms);
    return () => window.clearTimeout(timer);
  }, [active, ms]);
  return active && slow;
}
