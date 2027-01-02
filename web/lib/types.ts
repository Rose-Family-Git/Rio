export type HeartZone = {
  zone: number;
  key: string;
  name: string;
  low_percent: number;
  high_percent: number;
  low_bpm: number;
  high_bpm: number;
};

export type HeartSuggestion = {
  kind: "lthr" | "max_hr" | string;
  suggested_bpm: number;
  current_bpm: number;
  status: string;
  shown_at?: string | null;
  copy: string;
  use_label: string;
  keep_label: string;
  equal_weight: boolean;
};

export type HeartRateProfile = {
  method: string;
  method_label: string;
  method_sentence: string;
  safety: string;
  no_monitor: boolean;
  resting_hr: number | null;
  max_hr: number | null;
  custom: boolean;
  zones: HeartZone[];
  zone_method?: "karvonen" | "lthr" | string;
  lthr?: number | null;
  suggestions?: HeartSuggestion[];
};

export type Athlete = {
  id: string;
  email: string;
  display_name: string;
  username?: string;
  role: string;
  kind: "hosted" | "local" | string;
  today: string;
  legal_accepted?: boolean;
  legal_version?: string;
  next_session?: string | null;
  intervals_configured?: boolean;
  prefs: {
    timezone?: string;
    pace_units?: string;
    easy_pace?: string;
    easy_pace_unit?: string;
    no_watch?: boolean;
    intro_seen?: boolean | null;
    date_format?: string;
    show_ids?: boolean;
    compact?: boolean;
    preferred?: string;
    theme?: "light" | "dark" | "system";
    weekly_email?: boolean;
    units?: string;
    usual_long_m?: number | null;
    usual_long_note?: string;
    [key: string]: unknown;
  };
};

export type HeartWorkout = {
  zone: number;
  zone_name: string;
  low_bpm: number;
  high_bpm: number;
  pace_low: string;
  pace_high: string;
  pace_line: string;
  pace_note: string;
  estimate: "creating" | "ready" | string;
  qualifying?: number;
  qualifying_needed?: number;
  effort: string;
  safety: string;
};

export type Prescription = {
  line: string;
  tolerance: string;
  block: string;
  average?: string;
  heart?: HeartWorkout | null;
};

/** Goal or today's-800 splits. Present only on a race day. */
export type RaceSplits = {
  split_meters: number[];
  seconds: string[];
  clocks: string[];
  line: string;
  go_out_seconds: string;
  close_seconds: string;
  call: string;
  basis_seconds: string;
  race_meters: number;
  reason_codes: string[];
  ontology_version: string;
};

export type WorkoutFacts = {
  distance: string;
  pace: string;
  rest: string;
  reps: string;
};

/** One why line for this session. Separate from the purpose tag. */
export type WhyToday = {
  line: string;
  reason_code: string;
  family: string;
};

/** One pace line naming the rule and the input. */
export type PaceWhy = {
  line: string;
  reason_code: string;
  rule: string;
  input: string;
};

export type WorkoutCard = {
  date?: string;
  shown_date?: string;
  day_of_week?: string;
  template_id?: string;
  label?: string;
  purpose?: string;
  why_today?: WhyToday | null;
  pace_why?: PaceWhy | null;
  facts?: WorkoutFacts | null;
  prescription?: Prescription | null;
  race?: RaceSplits;
  race_today?: RaceSplits;
  actual?: {
    template_id?: string;
    completed?: boolean;
    missed?: boolean;
    skipped?: boolean;
    mark?: string;
    text?: string;
  } | null;
  reason_codes?: string[];
};

export type PhaseDay = {
  day?: string;
  short?: string;
  role?: string;
};

export type PhaseStep = {
  label?: string;
  text?: string;
};

export type HomeSeason = {
  inputs: {
    current_time: string;
    start_date: string;
    goal_time: string;
    goal_date: string;
  };
  digest: string;
  view: {
    days_remaining?: number | null;
    phase?: string;
    mark?: { week?: number; mark?: string } | null;
    focus?: string;
  };
  phase: {
    collapsed?: string;
    phase_line?: string;
    phase_length?: string;
    season_week?: string;
    panel?: {
      headline?: string;
      focus?: string;
      days?: PhaseDay[];
      steps?: PhaseStep[];
      marks?: string;
      note?: string;
    };
  } | null;
  pace_status?: string;
  next: WorkoutCard | null;
  upcoming: WorkoutCard[];
  next_days: WorkoutCard[];
  activities?: { date?: string; name?: string; id?: string; matched?: boolean; attribution?: string }[];
  notes: {
    date: string;
    note: { headline?: string; body?: string; carry_forward?: string };
    viewed: boolean;
  }[];
  logging?: string;
  next_session?: string | null;
  undo?: boolean;
  race?: RaceSplits;
  race_today?: RaceSplits;
};

export type TestPreview = {
  active: boolean;
  banner: string;
  runs: number;
  status: string;
};

export type RaceDateNotice = {
  notice?: string | null;
  taper?: string | null;
  fix?: boolean;
  fix_label?: string;
  fix_detail?: string;
};

export type RaceWeekItem = {
  id: string;
  group: string;
  label: string;
  ticked: boolean;
  when: string | null;
  minutes_before: number | null;
};

export type RaceWeek = {
  visible: boolean;
  heading: string;
  event: string;
  goal_date: string;
  shown_date: string;
  offset: number;
  label: string;
  start_time: string | null;
  start_hint: string;
  reason_codes: string[];
  reason_code?: string;
  groups: { id: string; title: string }[];
  items: RaceWeekItem[];
};

export type HrHint = {
  kind?: string;
  copy?: string;
  alarm_colour?: boolean;
};

export type HomeResponse = {
  today: string;
  athlete: Athlete;
  hello: string;
  strava_offer: boolean;
  copy: string;
  season: HomeSeason | null;
  next_session?: string | null;
  broken?: boolean;
  preview?: TestPreview;
  race_date?: RaceDateNotice;
  race_week?: RaceWeek | null;
  zone_weeks?: Record<string, { zone: number; name: string; seconds: number }[]>;
  zone_week_notes?: Record<string, string>;
  hr_hint?: HrHint | null;
};

export type CoreState = {
  today: string;
  completions: { date: string }[];
};

export type FoamState = {
  today: string;
  completions: { date: string }[];
};

export type InjuryState = {
  today: string;
  areas: {
    area_id: string;
    anchor_on: string;
    level: number;
    level_now: number;
    level_name: "easy" | "medium" | "hard";
    reason_codes?: string[];
  }[];
  completions: { date: string; block_id: string }[];
};

export type StretchState = {
  today: string;
  completions: { date: string; routine_id: string }[];
  spots: {
    region: string;
    severity: "mild" | "moderate" | "sharp";
    started_on: string;
    check_in_on: string;
    cleared: boolean;
  }[];
};

export type CurrentSeason = {
  today: string;
  inputs: {
    current_time: string;
    start_date: string;
    goal_time: string;
    goal_date: string;
  };
  plan?: {
    season_length_weeks?: number;
    start_date?: string;
    sessions?: {
      date?: string;
      day_of_week?: string;
      template_id?: string;
      reason_codes?: string[];
    }[];
    races?: { id?: string; date?: string; meters?: number; name?: string }[];
  };
  digest?: string;
  race?: RaceSplits;
  race_today?: RaceSplits;
  marks?: Record<string, string>;
  actuals?: Record<
    string,
    {
      template_id?: string;
      completed?: boolean;
      missed?: boolean;
      numbers?: unknown[];
      slots?: unknown[];
      mark?: string;
      text?: string;
      kind?: string;
      source?: string;
      committed?: boolean;
      unconfirmed?: boolean;
    }
  >;
};

export type PlanSession = {
  date: string;
  shown_date?: string;
  day_of_week?: string;
  week_number?: number;
  template_id?: string;
  label?: string;
  purpose?: string;
  why_today?: WhyToday | null;
  pace_why?: PaceWhy | null;
  target?: string;
  reason_codes?: string[];
  moved_by_week?: number;
  prescription?: Prescription | null;
  race?: RaceSplits;
  race_today?: RaceSplits;
};

export type PlanWeek = {
  week: number;
  phase: string;
  status: string | null;
  days_remaining: number | null;
  meters: number;
  volume: string;
};

export type PlanDay = {
  date: string;
  in_month: boolean;
  day: number;
  label: string;
  template_id: string;
  today: boolean;
};

export type PlanResponse = {
  inputs: CurrentSeason["inputs"];
  digest: string;
  marks: Record<string, string>;
  prefs: Athlete["prefs"] & {
    units?: string;
    confirm_adapt?: boolean;
    today?: string;
    easy_pace_phrase?: string;
    date_format?: string;
  };
  months: string[];
  month: string;
  month_title: string;
  calendar: PlanDay[][];
  weeks: PlanWeek[];
  sessions: PlanSession[];
  ignored_weeks?: number[];
  actuals?: CurrentSeason["actuals"];
  pace_status?: string;
  /** Went well / to watch for each plan week. Absent on an older response. */
  week_reviews?: Record<
    string,
    {
      shown: boolean;
      went_well: string[];
      to_watch: string[];
      unknown: boolean;
      reason_codes?: string[];
    }
  >;
  /** Seconds in each heart-rate zone for a plan week. Absent when no stream was saved. */
  zone_weeks?: Record<string, { zone: number; name: string; seconds: number }[]>;
  zone_week_notes?: Record<string, string>;
  hr_hint?: HrHint | null;
  preview?: TestPreview;
};

export type BikeLog = {
  date: string;
  minutes: number | null;
  distance_m: number | null;
  avg_hr: number | null;
  zones: number[] | null;
};

export type BikeOffer = {
  date: string;
  offer: boolean;
  suggest_first: boolean;
  minutes: number | null;
  swaps_used: number;
  swapped: boolean;
  zone2: { low_bpm: number; high_bpm: number; sentence: string } | null;
  log: BikeLog | null;
};

export type BikeWeek = {
  tracked: boolean;
  dates: string[];
  minutes: number;
  distance_m: number;
  zone2_seconds: number;
  zone_seconds: number;
};

export type WorkSummary = {
  tracked: boolean;
  done: number;
  label: string;
};

export type SeasonStat = { label: string; value: string };

export type StoredSeason = {
  inputs: CurrentSeason["inputs"];
  stats: SeasonStat[];
  /** The season Home and Plan open. Every other stored season is false. */
  current?: boolean;
};

export type PastSeasonsResponse = {
  today: string;
  seasons: StoredSeason[];
  open?: StoredSeason[];
};

export type ActivityRow = {
  date?: string;
  shown_date?: string;
  name?: string;
  label?: string;
  template_id?: string;
  meters?: number | null;
  work?: string;
  distance?: string;
  hr?: string;
  heart_rate?: number | null;
  extra?: boolean;
  id?: string;
  /** False when this row is listed but its meters stay out of totals. */
  counts?: boolean;
  /** Visible Garmin line. Garmin, or Garmin and the device model. */
  attribution?: string;
};

export type LoggedActivity = {
  id: string;
  date: string;
  name: string;
  matched: boolean;
  reps: string;
  volume: string;
  heart_rate: string;
  attribution?: string;
};

export type RunLap = {
  rep?: string;
  target?: string;
  actual?: string;
  rest?: string;
};

export type RunCard = {
  id: string;
  date: string;
  shown_date: string;
  name: string;
  template_id?: string;
  status: string;
  detail: string;
  laps?: RunLap[];
  meters?: number;
  heart_rate?: number | null;
  counts?: boolean;
  attribution?: string;
  activity_id?: string;
  classification?: {
    family?: string;
    reason_codes?: string[];
    confidence?: string;
    ontology_version?: string;
    read_confirmed?: boolean;
  } | null;
};

export type WeekGroup = {
  title: string;
  open: boolean;
  cards: RunCard[];
};

export type ActivitiesResponse = {
  rows: ActivityRow[];
  all: ActivityRow[];
  cards?: RunCard[];
  groups?: WeekGroup[];
  summary?: {
    title?: string;
    distance?: string;
    runs?: number;
    counts?: Record<string, number>;
  };
  weekly_meters?: number[];
  heart?: { date: string; bpm: number }[];
  figures?: { distance: string; heart: string };
  length?: number;
  start_date?: string;
  goal_date?: string;
  notice?: string | null;
  logged?: LoggedActivity[];
  preview?: TestPreview;
};

export type ParameterRow = { Parameter: string; Value: string };

export type PrescriptionRow = {
  template_id?: string;
  prescribed_on?: string;
  parameters?: Record<string, unknown>;
  parameter_rows?: ParameterRow[];
  reason_codes?: string[];
  prose?: string;
};

export type FixturePrescription = {
  name: string;
  on: string;
  limiting_capacities?: unknown;
  rows: PrescriptionRow[];
  banner?: string | null;
  ontology_version?: string;
};

export type PlannedRow = {
  name: string;
  template_id: string;
  parameters?: Record<string, unknown>;
  parameter_rows?: ParameterRow[];
  reason_codes: string[];
  placeholder_date: string;
  ontology_version: string;
  source: string;
  prose: string;
  banner?: string | null;
};

export type LedgerBody = {
  as_of: string;
  entries: Record<string, unknown>[];
  emerging: Record<string, unknown>[];
  decaying: Record<string, unknown>[];
  banner?: string | null;
  deposits_rows: Record<string, unknown>[];
  emerging_rows: Record<string, unknown>[];
  decaying_rows: Record<string, unknown>[];
};

export type LapTable = {
  name?: string;
  date?: string;
  banner?: string | null;
  times?: (number | null)[];
  source?: string;
  laps?: { distance_m?: number; seconds?: number | null; rest_s?: number | null }[];
  distance_heading?: string;
  rows?: Record<string, string | number>[];
  family?: string;
  confidence?: string;
  reason_codes?: string[];
  prose?: string;
};

export type SessionResponse = {
  date: string;
  session: {
    date?: string;
    day_of_week?: string;
    template_id?: string;
    week_number?: number;
    reason_codes?: string[];
    target_outcome?: string;
  };
  actual: {
    template_id?: string;
    completed?: boolean;
    missed?: boolean;
    skipped?: boolean;
    mark?: string;
    text?: string;
    numbers?: unknown[];
    slots?: unknown[];
    auto_laps_undo?: boolean;
  } | null;
  quality: boolean;
  note: { headline?: string; body?: string; carry_forward?: string } | null;
  viewed: boolean | null;
  digest: string;
  label: string;
  quick_check?: {
    date?: string | null;
    answer?: string | null;
    template_id?: string | null;
    from_template?: string | null;
    reason_code?: string | null;
  } | null;
  purpose?: string;
  why_today?: WhyToday | null;
  pace_why?: PaceWhy | null;
  structure: string;
  target: string;
  reasons: string[];
  shown_date: string;
  facts?: WorkoutFacts | null;
  prescription?: Prescription | null;
  logging: string;
  confirm_adapt: boolean;
  show_id: boolean;
  boxes: number;
  seed: (number | null)[];
  seed_from_strava?: boolean;
  device_laps?: { role?: string; distance_m?: number; seconds?: number | null; trigger?: number; wkt_step?: number }[];
  auto_laps_merged?: boolean;
  auto_laps_undo?: boolean;
  classification?: { family?: string; reason_codes?: string[]; confidence?: string; ontology_version?: string } | null;
  read_classification?: {
    family?: string;
    reason_codes?: string[];
    confidence?: string;
    ontology_version?: string;
    read_confirmed?: boolean;
  } | null;
  device_activity_id?: string;
  original_laps?: { role?: string; distance_m?: number; seconds?: number | null }[];
  summary: string;
  match: { reps: string; work: string; heart_rate: string } | null;
  heart_rate: string;
  activity_id?: string;
  undo?: boolean;
  rest?: boolean;
  targets?: string[];
  race?: RaceSplits;
  race_today?: RaceSplits;
  zones?: {
    zones: { zone: number; name: string; seconds: number }[];
    above_seconds: number;
    target_zone: number | null;
    warning: string;
  } | null;
  hr_fallback?: string;
  hr_hint?: HrHint | null;
  average_hr?: number;
  max_hr?: number;
};

export type ResultWrite = SeasonWrite & {
  committed?: boolean;
  insight?: { status?: string; date?: string; id?: string };
  actuals?: Record<string, { mark?: string; numbers?: unknown[]; text?: string }>;
};

export type SeasonWrite = {
  inputs: CurrentSeason["inputs"];
  committed?: boolean;
  strava_offer?: boolean;
  plan?: unknown;
  digest?: string;
};

export type LibraryWorkout = {
  id: string;
  description: string;
  capacity: string;
  family: string;
  phases: number[];
};

export type LibraryResponse = {
  count: number;
  workouts: LibraryWorkout[];
  families: { id: string; label: string }[];
};

/** GET /library/{id}. Order on the focus card: name, description, sets and reps, Steps, purpose, pace. */
export type LibraryFocus = {
  id: string;
  name: string;
  description: string;
  sets_and_reps: string;
  steps: string[] | null;
  purpose: string;
  pace: string;
};

export type ProfileField = {
  label: string;
  value: string;
};

export type ProfileResponse = {
  ready: boolean;
  fields: ProfileField[];
  profile_key?: string;
  goal_time?: string;
  goal_override?: string | null;
  shown_goal?: string;
  inputs?: {
    current_time?: string;
    start_date?: string;
    goal_time?: string;
    goal_date?: string;
  };
  easy_pace?: string;
  easy_pace_unit?: string;
  easy_pace_phrase?: string;
  usual_long_m?: number | null;
  usual_long_note?: string;
  usual_long_locked?: boolean;
  prefs?: {
    date_format?: string;
    compact?: boolean;
    [key: string]: unknown;
  };
};

export type AuthResult = {
  email: string;
  display_name: string;
  kind: string;
  confirm?: boolean;
  message?: string;
  username?: string;
  needs_username?: boolean;
};

export type UsernameState = {
  username: string;
  can_change: boolean;
  next_change_on: string | null;
  needs_username?: boolean;
  reason_code?: string;
  message?: string;
};

export type ReviewRow = {
  id: string;
  body: string;
  pr: string;
  pr_label: string;
  pr_seconds: string;
  created_at: string;
  reason_code: string;
  rule_version: number;
  stars?: number | null;
};

export type ReviewMine = {
  review: ReviewRow | null;
  form_token: string;
  hidden_field: string;
  form_configured?: boolean;
  reason_code?: string;
  detail?: string;
};

/** GET /pace-charts. `targets` is present when the flag is `all`. */
export type PacePoint = {
  date?: string;
  seconds?: number;
  week?: number;
  template_id?: string;
  mark?: string;
};

export type PaceWeek = {
  week?: number;
  mark?: string;
};

export type PaceTarget = {
  date?: string;
  seconds?: number;
  week?: number;
  template_id?: string;
};

export type PaceCharts = {
  mode?: string;
  ontology_version?: string;
  points?: PacePoint[];
  weeks?: PaceWeek[];
  targets?: PaceTarget[];
  reason_codes?: string[];
};

export type QuickCheckOffer = {
  reason_code?: string;
  to?: string;
  day_of_week?: string;
};

export type QuickCheckResult = {
  ok?: boolean;
  changed?: boolean;
  reason_code?: string;
  date?: string | null;
  template_id?: string | null;
  from_template?: string | null;
  offer?: QuickCheckOffer | null;
  pace_line?: string | null;
};

/** POST /seasons/current/race-adjustment. gaps and gap_line are read when present. */
export type RaceAdjustment = SeasonWrite & {
  reason_code?: string;
  reason_codes?: string[];
  keep?: string | null;
  gap_line?: string;
  gaps?: { meters?: number; typed_clock?: string; model_clock?: string }[];
  actuals?: CurrentSeason["actuals"];
  plan?: CurrentSeason["plan"];
};

/** GET /seasons/current/recap. The screen shows `lines` as returned. */
export type RecapPart = {
  phase?: number | null;
  week_numbers?: number[];
  lines?: string[];
  went_well?: string[];
  to_watch?: string[];
  entries?: {
    week?: number;
    recap?: { completed?: string; marks?: string; volume?: string; next?: string };
    review?: {
      shown?: boolean;
      went_well?: string[];
      to_watch?: string[];
      unknown?: boolean;
      reason_codes?: string[];
    };
  }[];
  numbers?: {
    sessions_done?: number;
    sessions?: number;
    volume_m?: number;
    weeks_marked?: number;
  };
  reason_codes?: string[];
};

export type RecapReport = {
  block?: RecapPart;
  season?: RecapPart;
  reason_codes?: string[];
};
