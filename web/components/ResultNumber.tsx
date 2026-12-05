"use client";

import { useLayoutEffect, useState } from "react";
import { claimRareWin, instantResult, shouldCelebrate } from "@/lib/motion";

const SEEN_KEY = "rio-rare-win";

/**
 * The result number is the final value on the first paint.
 * A rare win springs and bursts once. Any other mark stays still.
 */
export function ResultNumber({
  text,
  mark,
  onceId,
}: {
  text: string;
  mark?: string | null;
  onceId: string;
}) {
  const shown = instantResult(text);
  const [play, setPlay] = useState(false);

  useLayoutEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!shouldCelebrate(mark, reduce)) return;
    const claim = claimRareWin(window.sessionStorage.getItem(SEEN_KEY), onceId);
    if (!claim.play) return;
    window.sessionStorage.setItem(SEEN_KEY, claim.next);
    // The class has to be on before paint so the spring starts with the number.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setPlay(true);
  }, [mark, onceId]);

  return (
    <span className={play ? "rio-result-num is-rare" : "rio-result-num"}>
      <span className="rio-result-figure">{shown}</span>
      {play ? (
        <span className="rio-win-burst" aria-hidden="true">
          <i />
          <i />
          <i />
          <i />
          <i />
        </span>
      ) : null}
    </span>
  );
}
