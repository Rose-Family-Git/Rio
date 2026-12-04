/** One visible line for a chart. Several Garmin models collapse to the word Garmin. */

export function chartAttribution(labels: Array<string | undefined | null>): string {
  const seen: string[] = [];
  for (const label of labels) {
    const text = (label || "").trim().replace(/\s+/g, " ");
    if (text && !seen.includes(text)) seen.push(text);
  }
  if (seen.length === 0) return "";
  if (seen.length === 1) return seen[0];
  return "Garmin";
}
