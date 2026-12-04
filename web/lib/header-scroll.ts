/** Phone header hide-on-scroll. The breakpoint matches `max-width: 720px` in globals.css. */

export const PHONE_HEADER_QUERY = "(max-width: 720px)";

/** A smaller move is treated as a hold, so a tap does not hide the bar. */
export const HEADER_SCROLL_SLOP = 8;

/** The bar stays put until the page has moved past the phone header. */
export const HEADER_HIDE_AFTER = 52;

export type HeaderScroll = {
  hidden: boolean;
  anchorY: number;
};

/**
 * Phones hide the top bar while the page moves down and show it while the page moves up.
 * A wide screen, and the top of the page, keep the bar visible.
 */
export function stepHeaderScroll(state: HeaderScroll, y: number, phone: boolean): HeaderScroll {
  const top = y <= 0 ? 0 : y;
  if (!phone || top <= 0) {
    if (!state.hidden && state.anchorY === top) return state;
    return { hidden: false, anchorY: top };
  }
  const delta = top - state.anchorY;
  if (delta > HEADER_SCROLL_SLOP && top > HEADER_HIDE_AFTER) {
    if (state.hidden && state.anchorY === top) return state;
    return { hidden: true, anchorY: top };
  }
  if (delta < -HEADER_SCROLL_SLOP) {
    if (!state.hidden && state.anchorY === top) return state;
    return { hidden: false, anchorY: top };
  }
  return state;
}
