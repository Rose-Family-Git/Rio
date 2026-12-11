import type { PaceWhy, WhyToday } from "@/lib/types";

/** One why line and one pace line. The purpose tag stays a separate element. */
export function WhyLines({ why, pace }: { why?: WhyToday | null; pace?: PaceWhy | null }) {
  const whyLine = (why?.line || "").trim();
  const paceLine = (pace?.line || "").trim();
  if (!whyLine && !paceLine) return null;
  return (
    <>
      {whyLine ? <p className="rio-why-today">{whyLine}</p> : null}
      {paceLine ? <p className="rio-pace-why">{paceLine}</p> : null}
    </>
  );
}
