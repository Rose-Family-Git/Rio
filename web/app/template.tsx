import type { ReactNode } from "react";
import { PageMotion } from "@/components/PageMotion";

/**
 * The page shell remounts on navigation. PageMotion plays the enter there.
 * A layout would persist, so the transition would never start.
 */
export default function Template({ children }: { children: ReactNode }) {
  return <PageMotion>{children}</PageMotion>;
}
