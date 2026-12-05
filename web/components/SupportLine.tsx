import { SUPPORT_COPY, SUPPORT_EMAIL } from "@/lib/support-copy";

/** The same sentence on the splash, on auth, and under signed-in pages. */
export function SupportLine() {
  const at = SUPPORT_COPY.indexOf(SUPPORT_EMAIL);
  const before = SUPPORT_COPY.slice(0, at);
  const after = SUPPORT_COPY.slice(at + SUPPORT_EMAIL.length);
  return (
    <p className="rio-support-line">
      {before}
      <a href={`mailto:${SUPPORT_EMAIL}`}>{SUPPORT_EMAIL}</a>
      {after}
    </p>
  );
}
