/** Fake coach sign-up mockup. These people are not accounts. */

export type CoachRequest = {
  name: string;
  team: string;
  goals: string;
};

export const SAMPLE_REQUEST: CoachRequest = {
  name: "Avery Sample",
  team: "North Loop Club",
  goals: "I coach adults at a small club and want an 800 plan they can follow together.",
};

export type QueryValue = string | string[] | undefined;

export function one(value: QueryValue): string {
  const raw = Array.isArray(value) ? value[0] : value;
  return typeof raw === "string" ? raw.trim() : "";
}

export function requestFromQuery(query: {
  name?: QueryValue;
  team?: QueryValue;
  goals?: QueryValue;
}): CoachRequest | null {
  const name = one(query.name);
  const goals = one(query.goals);
  if (!name || !goals) return null;
  return { name, team: one(query.team), goals };
}

export type QueueStatus = "pending" | "approved" | "declined";

export type QueueApplicant = {
  id: string;
  name: string;
  email: string;
  team: string;
  submitted: string;
  goals: string;
  status: QueueStatus;
};

export const PENDING_APPLICANTS: readonly QueueApplicant[] = [
  {
    id: "sample-1",
    name: "Avery Sample",
    email: "avery.sample@example.com",
    team: "North Loop Club",
    submitted: "December 2, 2026",
    goals: "I coach adults at a small club and want an 800 plan they can follow together.",
    status: "pending",
  },
  {
    id: "sample-2",
    name: "Jordan Example",
    email: "jordan.example@example.com",
    team: "",
    submitted: "December 8, 2026",
    goals: "I would like to try coaching one adult athlete through an 800 season.",
    status: "pending",
  },
  {
    id: "sample-3",
    name: "Casey Placeholder",
    email: "casey.placeholder@example.com",
    team: "Harbor Track Club",
    submitted: "December 14, 2026",
    goals: "Our club is adding an 800 group. I want a shared plan and a place to leave notes.",
    status: "pending",
  },
];

export const REVIEWED_APPLICANTS: readonly QueueApplicant[] = [
  { ...PENDING_APPLICANTS[0], status: "approved" },
  { ...PENDING_APPLICANTS[1], status: "declined" },
];

export type QueueView = "pending" | "empty" | "reviewed";

export function queueView(value: QueryValue): QueueView {
  const raw = one(value);
  if (raw === "empty" || raw === "reviewed") return raw;
  return "pending";
}

export function applicantsFor(view: QueueView): QueueApplicant[] {
  if (view === "empty") return [];
  const source = view === "reviewed" ? REVIEWED_APPLICANTS : PENDING_APPLICANTS;
  return source.map((row) => ({ ...row }));
}

export const STATUS_LABEL: Record<QueueStatus, string> = {
  pending: "Pending",
  approved: "Approved",
  declined: "Declined",
};
