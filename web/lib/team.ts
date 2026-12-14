/** Athlete team join. Health names start off and move as one share. */

export const CONSENT_VERSION = "teams/v1";

export type StoredShare = {
  plan: boolean;
  results: boolean;
  health: boolean;
};

export type TeamShare = StoredShare & {
  heart_rate: boolean;
  injuries: boolean;
  recovery: boolean;
};

export type TeamProposal = {
  id: string;
  kind: "main_race";
  status: "pending";
  summary: string;
  reason_code: string;
};

export type TeamChange = {
  id: string;
  at: string;
  reason_code: string;
  summary: string;
};

export type TeamNotice = {
  id: string;
  body: string;
  at: string;
  reason_code: string;
};

export type TeamMembership = {
  team_id: string;
  coach_id: string;
  coach_name: string;
  status: "active";
  share: StoredShare;
};

export type TeamMine = {
  teams: { team_id: string; members: { display_name: string; status: string; share: StoredShare }[] }[];
  membership: TeamMembership | null;
  proposals: TeamProposal[];
  changes: TeamChange[];
  notices?: TeamNotice[];
  reason_code: string;
};

export type JoinTeamBody = {
  code: string;
  adult: true;
  consent_version: string;
  share: StoredShare;
};

const CODE = /^[A-Za-z0-9]{8}$/;

/** Plan and results on. Heart rate, injuries, and recovery routines off. */
export function defaultShare(): TeamShare {
  return {
    plan: true,
    results: true,
    health: false,
    heart_rate: false,
    injuries: false,
    recovery: false,
  };
}

/** The three health names follow the one stored health flag. Plan stays on. */
export function shareFromStored(share: Partial<StoredShare> | null | undefined): TeamShare {
  const health = share?.health === true;
  return {
    plan: true,
    results: share?.results !== false,
    health,
    heart_rate: health,
    injuries: health,
    recovery: health,
  };
}

export function storedShare(share: TeamShare): StoredShare {
  return { plan: true, results: share.results, health: share.health };
}

/** The three health names are one flag. */
export function withHealth(share: TeamShare, on: boolean): TeamShare {
  return {
    ...share,
    health: on,
    heart_rate: on,
    injuries: on,
    recovery: on,
  };
}

export function healthTogether(share: TeamShare): boolean {
  return share.heart_rate === share.injuries && share.injuries === share.recovery && share.recovery === share.health;
}

/** The join button stays off until the 18+ box is checked and the code is 8 characters. */
export function joinAllowed(adult: boolean, code: string): boolean {
  return adult === true && CODE.test(code.trim());
}

export function coachChangeHeading(name: string): string {
  const coach = name.trim() || "your coach";
  return `What ${coach} changed`;
}
