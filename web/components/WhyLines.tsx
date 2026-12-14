import { swapWhyLine } from "@/lib/race-vs-plan";
import type { PaceWhy, WhyToday } from "@/lib/types";

/** One why line and one pace line. A swapped day adds its own why line. */
export function WhyLines({
  why,
  pace,
  codes,
}: {
  why?: WhyToday | null;
  pace?: PaceWhy | null;
  codes?: readonly string[] | null;
}) {
  const whyLine = (why?.line || "").trim();
  const paceLine = (pace?.line || "").trim();
  const swapLine = swapWhyLine(codes);
  if (!whyLine && !paceLine && !swapLine) return null;
  return (
    <>
      {whyLine ? <p className="rio-why-today">{whyLine}</p> : null}
      {swapLine ? (
        <p className="rio-why-today" data-testid="race-adjust-why">
          {swapLine}
        </p>
      ) : null}
      {paceLine ? <p className="rio-pace-why">{paceLine}</p> : null}
    </>
  );
}
