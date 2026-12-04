/** Leader type stays inside the stretch diagram. The size is CSS pixels, scaled into the viewBox, then capped so the longest label fits the side gutter. */

const CHAR = 0.62;
const FIT = 0.92;

export function diagramRoom(viewBox: string, column: number, side: "left" | "right"): number {
  const parts = viewBox.trim().split(/[\s,]+/).map(Number);
  const x = parts[0] ?? 0;
  const width = parts[2] ?? 0;
  if (side === "left") return column - x;
  return x + width - column;
}

export function diagramLabelUnits(
  cssPx: number,
  viewBoxWidth: number,
  cssWidth: number,
  leftRoom: number,
  rightRoom: number,
  leftChars = 14,
  rightChars = 17,
): number {
  if (!(cssWidth >= 8) || !(viewBoxWidth >= 1) || !(cssPx > 0)) return cssPx;
  const fitted = (cssPx * viewBoxWidth) / cssWidth;
  const leftCap = leftRoom > 0 ? leftRoom / (leftChars * CHAR) : fitted;
  const rightCap = rightRoom > 0 ? rightRoom / (rightChars * CHAR) : fitted;
  const cap = Math.min(leftCap, rightCap) * FIT;
  return Math.min(fitted, Math.max(cap, 1));
}
