/** Plain family names for the one-line classification check. Display only. */

export type StoredClassification = {
  family?: string;
  reason_codes?: string[];
  confidence?: string;
  ontology_version?: string;
  read_confirmed?: boolean;
} | null;

const FAMILY_NAMES: Record<string, string> = {
  aerobic: "Easy run",
  long_run: "Long run",
  tempo: "Tempo",
  threshold: "Threshold cruise",
  aerobic_power: "Aerobic power reps",
  speed_endurance: "Speed endurance",
  anaerobic_capacity: "Anaerobic",
  max_velocity: "Max velocity",
  speed: "Speed",
  steady: "Steady",
  race_readiness: "Race readiness",
  unsure: "Not sure yet — check laps",
};

export function familyName(family: unknown): string {
  if (typeof family !== "string" || !family.trim()) return "";
  return FAMILY_NAMES[family] || "";
}

export function readLine(classification: StoredClassification | undefined): string {
  if (!classification || typeof classification !== "object") return "";
  const name = familyName(classification.family);
  if (!name) return "";
  if (classification.family === "unsure") return name;
  return `Read as: ${name}`;
}

export function hubActivityId(value: unknown): string {
  if (typeof value !== "string" || !value.trim()) return "";
  const text = value.trim();
  return text.startsWith("intervals-") ? text.slice("intervals-".length) : text;
}
