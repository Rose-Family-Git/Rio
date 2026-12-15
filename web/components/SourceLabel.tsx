/** The Activity-list source line. You + Garmin, or You + the device name. */

export function SourceLabel({ text }: { text: string }) {
  const shown = text.trim();
  if (!shown) return null;
  return <p className="rio-run-attribution">{shown}</p>;
}
