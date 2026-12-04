import type { ReactNode } from "react";
import { ViewTransition } from "react";
import { PageMotion } from "@/components/PageMotion";

/**
 * Enter and exit on each navigation. A layout would persist, so the
 * transition lives here. Browsers without the API use the fallback in PageMotion.
 */
export default function Template({ children }: { children: ReactNode }) {
  return (
    <ViewTransition enter="rio-enter" exit="rio-exit" default="none">
      <PageMotion>{children}</PageMotion>
    </ViewTransition>
  );
}
