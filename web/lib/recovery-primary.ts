/** The forward step on one recovery issue. Empty means the issue is holding, so no primary. */
export type RecoveryPrimary = "select" | "check-in" | "";

export function recoveryPrimary(input: { marked: boolean; bone: boolean; waiting: boolean }): RecoveryPrimary {
  if (!input.marked) return "select";
  if (!input.bone && input.waiting) return "check-in";
  return "";
}
