/** Admin review queue. The count is display only. No score, no model. */

export const QUEUE_REASONS = [
  { id: "link", label: "Link" },
  { id: "personal", label: "Personal" },
  { id: "abuse", label: "Abuse" },
  { id: "confidential", label: "Confidential" },
  { id: "fake", label: "Fake" },
  { id: "medical", label: "Medical" },
] as const;

export type QueueReason = (typeof QUEUE_REASONS)[number]["id"];

export type AdminReview = {
  id: string;
  username: string;
  body: string;
  pr: string;
  pr_label: string;
  reason_code: string;
  created_at: string;
  days_left: number;
};

/** The sentence next to a held review. Zero and a bad count both say 0 days left. */
export function daysLeftLabel(days: unknown): string {
  const count = typeof days === "number" && Number.isInteger(days) && days > 0 ? days : 0;
  if (count === 1) return "1 day left";
  return `${count} days left`;
}
