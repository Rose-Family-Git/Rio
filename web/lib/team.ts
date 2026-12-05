/** Athlete team join. Health names start off and move as one share. */

export type TeamShare = {
  plan: boolean;
  results: boolean;
  health: boolean;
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

export type TeamMember = {
  team_id: string;
  coach_name: string;
  status: "active";
  share: TeamShare;
  reason_code: string;
};

export type TeamHome = {
  member: TeamMember | null;
  proposals: TeamProposal[];
  changes: TeamChange[];
  reason_code: string;
};

export type JoinTeamBody = {
  code: string;
  adult: boolean;
} & TeamShare;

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
