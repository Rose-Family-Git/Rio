/** VIS-07. Where a message goes. The visual-plan PDF is not in the repo. */

export type FeedbackKind = "done" | "choice" | "field";

export type FeedbackSurface = "toast" | "modal" | "inline";

/**
 * A finished action that needs no answer is a toast.
 * A choice, including one that cannot be undone, is a modal.
 * A field error stays under the field.
 */
export function feedbackSurface(kind: FeedbackKind): FeedbackSurface {
  if (kind === "done") return "toast";
  if (kind === "choice") return "modal";
  return "inline";
}
