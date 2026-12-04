"use client";

import { usePathname } from "next/navigation";
import { useLayoutEffect, useRef, type ReactNode } from "react";
import {
  PAGE_MOTION_CEILING_MS,
  pageNeedsFallback,
  pageMovesWithViewTransitions,
  readPageMotionSupport,
  shouldPlayPageEnter,
} from "@/lib/motion";

let paintedPath: string | null = null;

/**
 * Marks a client navigation so the view transition can run without the
 * stagger, and plays the same enter when the browser has no view transition.
 */
export function PageMotion({ children }: { children: ReactNode }) {
  const path = usePathname();
  const ref = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const node = ref.current;
    const previous = paintedPath;
    paintedPath = path;
    if (!node || !shouldPlayPageEnter(previous, path)) return;
    const support = readPageMotionSupport();
    if (!pageMovesWithViewTransitions(support) && !pageNeedsFallback(support)) return;
    document.documentElement.dataset.rioVt = "1";
    if (!pageNeedsFallback(support)) return;
    node.classList.add("is-fallback");
    window.setTimeout(() => node.classList.remove("is-fallback"), PAGE_MOTION_CEILING_MS);
  }, [path]);

  return (
    <div ref={ref} className="rio-page-motion">
      {children}
    </div>
  );
}
