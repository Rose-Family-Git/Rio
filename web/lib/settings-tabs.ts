/** Short Settings tabs. Hashes keep the old section ids working. */

export const SETTINGS_TABS = [
  { id: "profile", label: "Profile", hash: "toc-profile" },
  { id: "account", label: "Account", hash: "toc-account" },
  { id: "training", label: "Training & logging", hash: "toc-logging" },
  { id: "connections", label: "Connections", hash: "toc-intervals" },
  { id: "data", label: "Data & privacy", hash: "toc-data" },
] as const;

export type SettingsTabId = (typeof SETTINGS_TABS)[number]["id"];

const HASH_TAB: Record<string, SettingsTabId> = {
  "toc-profile": "profile",
  "profile-goal": "profile",
  "profile-easy-pace": "profile",
  "toc-account": "account",
  "toc-team": "account",
  "toc-logging": "training",
  "toc-heart-rate": "training",
  "toc-preferences": "training",
  "toc-intervals": "connections",
  "toc-data": "data",
  "toc-email": "data",
  "toc-privacy": "data",
  "toc-about": "data",
  "toc-danger-zone": "data",
};

export function settingsTabs(intervals: boolean): readonly (typeof SETTINGS_TABS)[number][] {
  return SETTINGS_TABS.filter((tab) => intervals || tab.id !== "connections");
}

export function tabFromHash(hash: string, intervals: boolean): SettingsTabId {
  const id = hash.replace(/^#/, "");
  const tab = HASH_TAB[id] || (id ? "account" : "account");
  if (tab === "connections" && !intervals) return "account";
  return tab;
}

export function sectionFromHash(hash: string): string {
  return hash.replace(/^#/, "");
}

export function tabHash(tab: SettingsTabId): string {
  return SETTINGS_TABS.find((item) => item.id === tab)?.hash || "toc-account";
}
