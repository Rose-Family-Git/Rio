/** Screen size of a body-map hit. The acceptance floor is 44 CSS pixels. */
export const BODY_HIT_PX = 44;

/**
 * Grow a region span, in SVG user units, until it is at least 44 CSS pixels.
 * Half a pixel is added so subpixel layout still measures at least 44.
 * A span that is already that tall or wide stays as drawn.
 */
export function hitSpanUnits(spanUnits: number, cssWidth: number, viewBoxWidth: number): number {
  if (!(cssWidth >= 8) || !(viewBoxWidth >= 1) || !(spanUnits >= 0)) return spanUnits;
  const scale = cssWidth / viewBoxWidth;
  const minUnits = (BODY_HIT_PX + 0.5) / scale;
  if (spanUnits >= minUnits) return spanUnits;
  return minUnits;
}
