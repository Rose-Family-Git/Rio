import type { ConfirmLink } from "./confirm-link";
import type { PromptReply, SkewReport } from "./review-prompt";
import type { EventWrite, ExerciseWrite } from "./coach-dialogs";
import type { CoachAthlete, CoachRoster, TeamInvite, TeamMine } from "./team-home";
import type { AdminReview, QueueReason } from "./review-queue";
import type { JoinTeamBody, StoredShare, TeamMine as AthleteTeam } from "./team";
import type { LogRunBody, ManualList } from "./log-run";
import type { SupportState, SupportWrite } from "./support-log";
import { resetHeartRateSaved } from "./landing.ts";
import { isPublicPath } from "./public-routes.ts";
import { markTermsRequired } from "./terms-flag.ts";
import type {
  ActivitiesResponse,
  Athlete,
  LibraryFocus,
  LibraryResponse,
  ProfileResponse,
  AuthResult,
  UsernameState,
  ReviewMine,
  CurrentSeason,
  HomeResponse,
  LapTable,
  LedgerBody,
  PastSeasonsResponse,
  PaceCharts,
  FixturePrescription,
  PlannedRow,
  PlanResponse,
  RaceWeek,
  ResultWrite,
  StretchState,
  CoreState,
  FoamState,
  InjuryState,
  BikeOffer,
  BikeWeek,
  WorkSummary,
  HeartRateProfile,
  RaceAdjustment,
  SeasonWrite,
  SessionResponse,
} from "./types";

export class ApiError extends Error {
  status: number;
  reason: string;

  constructor(status: number, message: string, reason = "") {
    super(message);
    this.status = status;
    this.reason = reason;
  }
}

export function apiBase(): string {
  const raw = process.env.NEXT_PUBLIC_RIO_API_URL || "http://localhost:8000";
  return raw.replace(/\/$/, "");
}

const PREVIEW_KEY = "rio_test_preview";

export function previewing(): boolean {
  if (typeof window === "undefined") return false;
  return window.sessionStorage.getItem(PREVIEW_KEY) === "1";
}

export function startPreview(): void {
  window.sessionStorage.setItem(PREVIEW_KEY, "1");
}

export function stopPreview(): void {
  window.sessionStorage.removeItem(PREVIEW_KEY);
}

/** Long enough for a free Render wake. The old 15s cap gave up while the host was still starting. */
export const API_TIMEOUT_MS = 60_000;

/** Long enough that a sign-in prefetch is still warm when Home mounts. */
export const GET_CACHE_MS = 30_000;
const inflightGets = new Map<string, Promise<unknown>>();
const settledGets = new Map<string, { at: number; value: unknown }>();
let getGeneration = 0;
let homeHandoff: Promise<HomeResponse> | null = null;

function dropGetCache(): void {
  getGeneration += 1;
  settledGets.clear();
  inflightGets.clear();
  homeHandoff = null;
}

/** Keep a value the next GET would otherwise miss, such as a heart rate just saved. */
export function rememberRead(path: string, value: unknown): void {
  settledGets.set(path, { at: Date.now(), value });
}

const BROWSER_KEYS = ["rio_test_preview", "rio_landing", "rio_hr_prompt_dismissed", "rio_mark_intro", "rio-nav-path"];

/** Drop cached reads and this tab's runner flags. Used on log out and on a 401. */
export function clearClientSession(): void {
  dropGetCache();
  resetHeartRateSaved();
  if (typeof window === "undefined") return;
  try {
    for (const key of BROWSER_KEYS) window.sessionStorage.removeItem(key);
  } catch {
    /* A private window still drops the memory cache. */
  }
}

/** Drop cached reads without clearing UI flags. A restored page re-reads the session. */
export function forgetReads(): void {
  dropGetCache();
}

let leaving = false;
let checking = false;

function noteUnauthorized(path: string): void {
  if (path.startsWith("/auth/") || path.startsWith("/health")) return;
  if (typeof window === "undefined" || leaving || checking) return;
  if (isPublicPath(window.location.pathname)) return;
  // A 401 on one read can be a page error while the session is still valid.
  // Redirect only when the session itself is gone.
  checking = true;
  void refreshSession()
    .then((next) => {
      if (next.status === "in") return;
      clearClientSession();
      leaving = true;
      window.location.replace("/sign-in");
    })
    .finally(() => {
      checking = false;
    });
}

/** Home reads this exact path. Kept aside so the next `api.home(false)` reuses it. */
export function prefetchHome(): Promise<HomeResponse> {
  if (homeHandoff) return homeHandoff;
  const pending = request<HomeResponse>("/home?just_generated=false");
  homeHandoff = pending;
  const timer = setTimeout(() => {
    if (homeHandoff === pending) homeHandoff = null;
  }, GET_CACHE_MS);
  if (typeof timer === "object" && timer && "unref" in timer) timer.unref();
  void pending.then(
    () => undefined,
    () => {
      clearTimeout(timer);
      if (homeHandoff === pending) homeHandoff = null;
    },
  );
  return pending;
}

/** Sync read of a warm Home GET so the first paint can skip the grey skeleton. */
export function peekHome(justGenerated = false): HomeResponse | null {
  if (justGenerated || previewing()) return null;
  const hit = settledGets.get("/home?just_generated=false");
  if (hit && Date.now() - hit.at < GET_CACHE_MS) return hit.value as HomeResponse;
  return null;
}

export function isSignedOut(error: unknown): boolean {
  if (!(error instanceof ApiError)) return false;
  if (error.status === 401) return true;
  if (error.status === 403 && error.reason === "terms_required") return false;
  return error.status === 403;
}

/** True when a signed-in read was refused until the current Terms are accepted. */
export function termsRequired(error: unknown): boolean {
  return error instanceof ApiError && error.status === 403 && error.reason === "terms_required";
}

function isWakeStatus(status: number): boolean {
  return status === 502 || status === 503 || status === 504;
}

async function requestOnce<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${apiBase()}${path}`, {
      ...init,
      credentials: "include",
      signal: AbortSignal.timeout(API_TIMEOUT_MS),
      headers: {
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...(init?.headers ?? {}),
        ...(init?.method && init.method !== "GET" && previewing() && !path.startsWith("/auth/sign-out")
          ? { "X-RIO-Preview": "test" }
          : {}),
      },
    });
  } catch {
    throw new ApiError(0, "The server could not be reached.");
  }
  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text) as unknown;
    } catch {
      data = null;
    }
  }
  if (!response.ok) {
    if (response.status === 401) noteUnauthorized(path);
    const rawDetail = data && typeof data === "object" && "detail" in data ? data.detail : null;
    const detail =
      typeof rawDetail === "string"
        ? rawDetail
        : rawDetail && typeof rawDetail === "object" && "code" in rawDetail && rawDetail.code === "terms_required"
          ? "Please agree to the Terms and Privacy Policy to continue."
          : "Something went wrong. Try again.";
    const reason =
      rawDetail && typeof rawDetail === "object" && "code" in rawDetail && typeof rawDetail.code === "string"
        ? rawDetail.code
        : data && typeof data === "object" && "reason_code" in data && typeof data.reason_code === "string"
          ? data.reason_code
          : "";
    const failed = new ApiError(response.status, detail, reason);
    if (termsRequired(failed)) markTermsRequired();
    throw failed;
  }
  return data as T;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const method = (init?.method || "GET").toUpperCase();
  if (method !== "GET") {
    dropGetCache();
    return requestOnce<T>(path, init);
  }
  const hit = settledGets.get(path);
  if (hit && Date.now() - hit.at < GET_CACHE_MS) return hit.value as T;
  const existing = inflightGets.get(path);
  if (existing) return existing as Promise<T>;
  const generation = getGeneration;
  const pending = requestOnce<T>(path, init)
    .then((value) => {
      if (generation === getGeneration) settledGets.set(path, { at: Date.now(), value });
      return value;
    })
    .catch(async (error: unknown) => {
      if (!(error instanceof ApiError) || !isWakeStatus(error.status)) throw error;
      await new Promise((resolve) => setTimeout(resolve, 1200));
      const value = await requestOnce<T>(path, init);
      if (generation === getGeneration) settledGets.set(path, { at: Date.now(), value });
      return value;
    });
  inflightGets.set(path, pending);
  // Attach a handler so a failed read does not reject the cleanup promise too.
  void pending.then(
    () => undefined,
    () => undefined,
  ).finally(() => {
    if (inflightGets.get(path) === pending) inflightGets.delete(path);
  });
  return pending;
}

const confirmInflight = new Map<string, Promise<{ ok: boolean; kind: string; message: string; refreshed?: boolean }>>();
const googleInflight = new Map<string, Promise<AuthResult>>();

/** One request per link. A remounted page reuses it instead of burning the token twice. */
export function confirmOnce(link: ConfirmLink) {
  const key = [link.type, link.token, link.accessToken, link.refreshToken].join("\n");
  const found = confirmInflight.get(key);
  if (found) return found;
  const pending = api.confirm({
    token: link.token,
    access_token: link.accessToken,
    refresh_token: link.refreshToken,
    type: link.type,
  });
  confirmInflight.set(key, pending);
  return pending;
}

export type SessionProbe = Athlete & { signed_in?: boolean };

export type AdjustResult = { reason_code?: string; committed?: boolean };

export function signedOutProbe(body: unknown): boolean {
  return Boolean(
    body &&
      typeof body === "object" &&
      "signed_in" in body &&
      (body as { signed_in?: unknown }).signed_in === false,
  );
}

export const api = {
  me: () => request<Athlete>("/auth/me"),

  /** 200 when signed out. A 401 here would show up in the browser console on public pages. */
  authSession: () => request<SessionProbe>("/auth/session"),

  signIn: (email: string, password: string) =>
    request<AuthResult>("/auth/sign-in", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  signUp: (name: string, email: string, password: string, username: string, legalAccepted = false, legalVersion = "") =>
    request<AuthResult>("/auth/sign-up", {
      method: "POST",
      body: JSON.stringify({
        name,
        email,
        password,
        username,
        legal_accepted: legalAccepted,
        legal_version: legalVersion,
      }),
    }),

  acceptLegal: (legalVersion: string, source = "") =>
    request<{ legal_accepted: boolean; legal_version: string }>("/legal/accept", {
      method: "POST",
      body: JSON.stringify({ legal_version: legalVersion, source }),
    }),

  legalStatus: () => request<{ legal_accepted: boolean; legal_version: string; reprompt: boolean }>("/legal/status"),

  hrConsent: () =>
    request<{ streams_opt_in: boolean; no_monitor: boolean; opt_in_at: string | null; opt_in_version: string | null }>(
      "/hr-consent",
    ),

  saveHrConsent: (streamsOptIn: boolean) =>
    request<{ streams_opt_in: boolean; no_monitor: boolean }>("/hr-consent", {
      method: "PUT",
      body: JSON.stringify({ streams_opt_in: streamsOptIn }),
    }),

  deleteHrData: () =>
    request<{ streams_opt_in: boolean; no_monitor: boolean; deleted: boolean; message: string }>("/hr-consent/delete", {
      method: "POST",
      body: JSON.stringify({}),
    }),

  username: () => request<UsernameState>("/username"),

  saveUsername: (username: string) =>
    request<UsernameState>("/username", {
      method: "PUT",
      body: JSON.stringify({ username }),
    }),

  reviewMine: () => request<ReviewMine>("/reviews/me"),

  reviewPrompt: (standing: boolean) =>
    request<PromptReply>(`/reviews/prompt${standing ? "?standing=1" : ""}`),

  reviewPromptShown: (standing: boolean) =>
    request<PromptReply>(`/reviews/prompt${standing ? "?standing=1" : ""}`, {
      method: "POST",
      body: JSON.stringify({ action: "shown" }),
    }),

  reviewPromptOptOut: () =>
    request<PromptReply>("/reviews/prompt", {
      method: "POST",
      body: JSON.stringify({ action: "opt_out" }),
    }),

  reviewSkew: () => request<SkewReport>("/admin/reviews/skew"),

  saveReview: (body: Record<string, unknown>, editing: boolean) =>
    request<ReviewMine>("/reviews", {
      method: editing ? "PATCH" : "POST",
      body: JSON.stringify(body),
    }),

  forgot: (email: string) =>
    request<{ ok: boolean; message: string }>("/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),

  resend: (email: string) =>
    request<{ ok: boolean; message: string }>("/auth/resend-confirmation", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),

  confirm: (body: {
    token: string;
    access_token?: string;
    refresh_token?: string;
    type?: string;
  }) =>
    request<{ ok: boolean; kind: string; message: string; refreshed?: boolean }>("/auth/confirm", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  reset: (body: {
    token: string;
    password: string;
    access_token?: string;
    refresh_token?: string;
    type?: string;
  }) =>
    request<{ ok: boolean; message: string }>("/auth/reset-password", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  accountMode: () => request<{ mode: "hosted" | "local" | "unconfigured" }>("/auth/availability"),

  /** A fresh authorize URL. The PKCE verifier lives on the API for this attempt only. */
  googleStart: () => requestOnce<{ url: string; redirect_uri?: string }>("/auth/google"),

  /** Exchange the code once. A remounted callback reuses the same request. */
  /** ID token from the button on this site. The raw nonce is not the one Google saw. */
  googleIdToken: (token: string, nonce: string) =>
    request<AuthResult>("/auth/google/id-token", {
      method: "POST",
      body: JSON.stringify({ token, nonce }),
    }),

  googleFinish: (code: string, flow: string) => {
    const key = `${code}\n${flow}`;
    const found = googleInflight.get(key);
    if (found) return found;
    const params = new URLSearchParams({ code, flow });
    const pending = requestOnce<AuthResult>(`/auth/google/callback?${params.toString()}`, {
      headers: { "X-RIO-Response": "json" },
    }).then((result) => {
      dropGetCache();
      return result;
    });
    googleInflight.set(key, pending);
    return pending;
  },

  /** 503 means accounts are local, which is when Streamlit hides Forgot password. */
  /** Hosted accounts are the ones that can email a reset link. Local is a 503. */
  accountsHosted: async (): Promise<boolean> => {
    try {
      await request<{ url: string }>("/auth/google");
      return true;
    } catch {
      return false;
    }
  },

  signOut: () => request<{ ok: boolean }>("/auth/sign-out", { method: "POST" }),

  changePassword: (currentPassword: string, newPassword: string) =>
    request<{ ok: boolean; message: string }>("/auth/password", {
      method: "POST",
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    }),

  changeEmail: (email: string, password: string) =>
    request<{ ok: boolean; email: string; message: string }>("/auth/email", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  deleteAccount: (body: { confirm: boolean; email?: string; password?: string; keep_review?: boolean }) =>
    request<{ deleted: boolean }>("/auth/delete", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  clearMarks: () =>
    request<CurrentSeason>("/seasons/current/clear", {
      method: "POST",
      body: JSON.stringify({ confirm: true }),
    }),

  resetPlan: () =>
    request<{ reset: boolean }>("/seasons/reset", {
      method: "POST",
      body: JSON.stringify({ confirm: true }),
    }),

  createSeason: (inputs: {
    current_time: string;
    start_date: string;
    goal_time: string;
    goal_date: string;
    usual_long_m?: number | null;
    weekly_km?: number | null;
  }) =>
    request<SeasonWrite>("/seasons", {
      method: "POST",
      body: JSON.stringify(inputs),
    }),

  currentSeason: async (): Promise<CurrentSeason | null> => {
    try {
      return await request<CurrentSeason>("/seasons/current");
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) return null;
      throw error;
    }
  },

  fixRaceDate: (digest: string) =>
    request<SeasonWrite>("/seasons/current/race-date", {
      method: "POST",
      body: JSON.stringify({}),
      headers: digest ? { "If-Match": digest } : {},
    }),

  addRace: (body: { date: string; meters: number; name?: string }, digest: string) =>
    request<SeasonWrite>("/seasons/current/races", {
      method: "POST",
      body: JSON.stringify(body),
      headers: digest ? { "If-Match": digest } : {},
    }),

  moveRace: (raceId: string, date: string, digest: string) =>
    request<SeasonWrite>(`/seasons/current/races/${encodeURIComponent(raceId)}`, {
      method: "PATCH",
      body: JSON.stringify({ date }),
      headers: digest ? { "If-Match": digest } : {},
    }),

  deleteRace: (raceId: string, digest: string) =>
    request<SeasonWrite>(`/seasons/current/races/${encodeURIComponent(raceId)}`, {
      method: "DELETE",
      headers: digest ? { "If-Match": digest } : {},
    }),

  saveRaceTime: (body: { date: string; time: string }, digest: string) =>
    request<SeasonWrite>("/seasons/current/race-time", {
      method: "POST",
      body: JSON.stringify(body),
      headers: digest ? { "If-Match": digest } : {},
    }),

  saveRaceAdjustment: (
    body: { date: string; time: string; splits: string[] } | { keep: "Keep my plan" },
    digest: string,
  ) =>
    request<RaceAdjustment>("/seasons/current/race-adjustment", {
      method: "POST",
      body: JSON.stringify(body),
      headers: digest ? { "If-Match": digest } : {},
    }),

  ignoreMark: (week: number, digest: string) =>
    request<SeasonWrite>("/seasons/current/ignore", {
      method: "POST",
      body: JSON.stringify({ week }),
      headers: digest ? { "If-Match": digest } : {},
    }),

  saveRaceChecklist: (body: { id: string; ticked: boolean } | { start_time: string }, digest: string) =>
    request<RaceWeek>("/seasons/current/race-checklist", {
      method: "POST",
      body: JSON.stringify(body),
      headers: digest ? { "If-Match": digest } : {},
    }),

  home: (justGenerated = false) => {
    const params = new URLSearchParams();
    params.set("just_generated", justGenerated ? "true" : "false");
    if (previewing()) params.set("preview", "test");
    if (!justGenerated && !previewing() && homeHandoff) {
      const pending = homeHandoff;
      homeHandoff = null;
      return pending;
    }
    return request<HomeResponse>(`/home?${params.toString()}`);
  },

  viewNote: (date: string, note: object) =>
    request("/seasons/current/notes", {
      method: "POST",
      body: JSON.stringify({ date, note, viewed: true }),
    }),

  patchSettings: (body: Record<string, unknown>) =>
    request<Athlete>("/settings", { method: "PATCH", body: JSON.stringify(body) }),

  heartRate: () => request<HeartRateProfile>("/heart-rate"),

  saveHeartRate: (body: Record<string, unknown>) =>
    request<HeartRateProfile>("/heart-rate", { method: "PUT", body: JSON.stringify(body) }),

  restingHr: (day?: string) => {
    const query = day ? `?day=${encodeURIComponent(day)}` : "";
    return request<{ day: string; resting_hr: number | null; saved: boolean; opt_in: boolean }>(
      `/heart-rate/resting${query}`,
    );
  },

  saveRestingHr: (restingHr: number, day: string) =>
    request<{ saved: boolean; history_written: boolean; day: string; resting_hr: number | null }>("/heart-rate/resting", {
      method: "PUT",
      body: JSON.stringify({ resting_hr: restingHr, day }),
    }),

  decideHeartSuggestion: (kind: string, action: string) =>
    request<HeartRateProfile>("/heart-rate/suggestions", {
      method: "POST",
      body: JSON.stringify({ kind, action }),
    }),

  autoLaps: (date: string, undo: boolean) =>
    request<{
      date: string;
      device_laps: SessionResponse["device_laps"];
      auto_laps_merged: boolean;
      auto_laps_undo: boolean;
      classification: SessionResponse["classification"];
      read_classification?: SessionResponse["read_classification"];
      original_laps: SessionResponse["original_laps"];
    }>(`/sessions/${encodeURIComponent(date)}/auto-laps`, {
      method: "POST",
      body: JSON.stringify({ undo }),
    }),

  looksRight: (activityId: string) =>
    request<{ ok: boolean; classification: SessionResponse["read_classification"] }>(
      `/activities/${encodeURIComponent(activityId)}/looks-right`,
      { method: "POST", body: JSON.stringify({}) },
    ),

  saveLaps: (date: string, splits: SessionResponse["device_laps"]) =>
    request<{
      date: string;
      device_laps: SessionResponse["device_laps"];
      auto_laps_merged: boolean;
      auto_laps_undo: boolean;
      classification: SessionResponse["classification"];
      read_classification?: SessionResponse["read_classification"];
      original_laps: SessionResponse["original_laps"];
    }>(`/sessions/${encodeURIComponent(date)}/laps`, {
      method: "POST",
      body: JSON.stringify({ splits: splits || [] }),
    }),

  watchless: (body: { date: string; outcome?: string; time?: string; missed?: boolean; auto_laps_undo?: boolean }) =>
    request("/seasons/current/watchless", { method: "POST", body: JSON.stringify(body) }),

  tooHard: (body: { date: string }) =>
    request<AdjustResult>("/seasons/current/too-hard", { method: "POST", body: JSON.stringify(body) }),

  moveDay: (body: { date: string }) =>
    request<AdjustResult>("/seasons/current/move", { method: "POST", body: JSON.stringify(body) }),

  skipDay: (body: { date: string }) =>
    request<AdjustResult>("/seasons/current/skip", { method: "POST", body: JSON.stringify(body) }),

  undoDay: () => request<AdjustResult>("/seasons/current/undo", { method: "POST", body: JSON.stringify({}) }),

  plan: (
    month?: string,
    inputs?: { current_time: string; start_date: string; goal_time: string; goal_date: string },
  ) => {
    const params = new URLSearchParams();
    if (month) params.set("month", month);
    if (inputs) {
      params.set("current_time", inputs.current_time);
      params.set("start_date", inputs.start_date);
      params.set("goal_time", inputs.goal_time);
      params.set("goal_date", inputs.goal_date);
    }
    if (previewing()) params.set("preview", "test");
    const suffix = params.toString();
    return request<PlanResponse>(`/plan${suffix ? `?${suffix}` : ""}`);
  },

  pastSeasons: () => request<PastSeasonsResponse>("/seasons/past"),

  deletePastSeason: (body: {
    current_time: string;
    start_date: string;
    goal_time: string;
    goal_date: string;
    confirm: boolean;
  }) =>
    request<{ deleted: boolean; inputs: PastSeasonsResponse["seasons"][number]["inputs"]; stats: PastSeasonsResponse["seasons"][number]["stats"] }>(
      "/seasons/past",
      { method: "DELETE", body: JSON.stringify(body) },
    ),

  activities: () => request<ActivitiesResponse>(previewing() ? "/activities?preview=test" : "/activities"),

  paceCharts: () => request<PaceCharts>("/pace-charts"),

  manualRuns: () => request<ManualList>("/manual"),

  logRun: (body: LogRunBody) =>
    request<ManualList>("/manual", { method: "POST", body: JSON.stringify(body) }),

  deleteRun: (id: string) =>
    request<ManualList>(`/manual/${encodeURIComponent(id)}`, { method: "DELETE" }),

  profile: () => request<ProfileResponse>("/profile"),

  saveGoal: (goalTime: string) =>
    request<ProfileResponse>("/profile/goal", {
      method: "PUT",
      body: JSON.stringify({ goal_time: goalTime }),
    }),

  library: (query?: { q?: string; family?: string; phase?: number }) => {
    const params = new URLSearchParams();
    if (query?.q) params.set("q", query.q);
    if (query?.family) params.set("family", query.family);
    if (typeof query?.phase === "number") params.set("phase", String(query.phase));
    const suffix = params.toString();
    return request<LibraryResponse>(`/library${suffix ? `?${suffix}` : ""}`);
  },

  libraryFocus: (templateId: string) =>
    request<LibraryFocus>(`/library/${encodeURIComponent(templateId)}`),

  session: (date: string) =>
    request<SessionResponse>(
      `/sessions/${encodeURIComponent(date)}${previewing() ? "?preview=test" : ""}`,
    ),

  postResult: (
    body: { date: string; text: string; slots?: (number | null)[] | null; auto_laps_undo?: boolean },
    digest: string,
  ) =>
    request<ResultWrite>("/seasons/current/results", {
      method: "POST",
      body: JSON.stringify(body),
      headers: digest ? { "If-Match": digest } : {},
    }),

  fixtureNames: () => request<{ fixtures: string[] }>("/fixtures"),

  fixtureSession: (name: string) => request<LapTable>(`/fixtures/session?name=${encodeURIComponent(name)}`),

  adminAccounts: () =>
    request<{ available: boolean; accounts: { email: string; display_name: string; role: string }[] }>("/admin/accounts"),

  adminMembership: () =>
    request<{
      available: boolean;
      reason_code: string;
      memberships: {
        team_id: string;
        coach_name: string;
        coach_email: string;
        athlete_name: string;
        athlete_email: string;
        status: string;
        share: { plan: boolean; results: boolean; health: boolean };
      }[];
    }>("/admin/membership"),

  setCoachRole: (email: string, role: "coach" | "athlete") =>
    request<{ email: string; role: string; reason_code: string }>("/admin/role", {
      method: "POST",
      body: JSON.stringify({ email, role }),
    }),

  coachRequestMe: () =>
    request<{
      request: {
        id: string;
        status: string;
        full_name: string;
        team_or_club: string;
        confirmed_adult_18_plus: boolean;
        coaching_goals: string;
        created_at: string;
        reviewed_at: string | null;
      } | null;
      reason_code: string;
    }>("/coach-requests/me"),

  submitCoachRequest: (body: {
    full_name: string;
    team_or_club: string;
    confirmed_adult_18_plus: boolean;
    coaching_goals: string;
  }) =>
    request<{
      request: {
        id: string;
        status: string;
        full_name: string;
        team_or_club: string;
        confirmed_adult_18_plus: boolean;
        coaching_goals: string;
        created_at: string;
        reviewed_at: string | null;
      };
      reason_code: string;
    }>("/coach-requests", { method: "POST", body: JSON.stringify(body) }),

  adminCoachRequests: () =>
    request<{
      requests: {
        id: string;
        email: string;
        full_name: string;
        team_or_club: string;
        coaching_goals: string;
        status: string;
        created_at: string;
        reviewed_at: string | null;
      }[];
    }>("/admin/coach-requests"),

  approveCoachRequest: (id: string) =>
    request<{ request: { id: string; status: string }; reason_code: string }>(
      `/admin/coach-requests/${encodeURIComponent(id)}/approve`,
      { method: "POST" },
    ),

  declineCoachRequest: (id: string) =>
    request<{ request: { id: string; status: string }; reason_code: string }>(
      `/admin/coach-requests/${encodeURIComponent(id)}/decline`,
      { method: "POST" },
    ),

  adminReviews: () => request<{ reviews: AdminReview[]; total: number }>("/admin/reviews"),

  publishReview: (id: string, confirm: boolean) =>
    request<{ reason_code: string; detail: string }>(`/admin/reviews/${encodeURIComponent(id)}/publish`, {
      method: "POST",
      body: JSON.stringify({ confirm }),
    }),

  removeReview: (id: string, reasonCode: QueueReason, confirm: boolean) =>
    request<{ reason_code: string; detail: string }>(`/admin/reviews/${encodeURIComponent(id)}/remove`, {
      method: "POST",
      body: JSON.stringify({ confirm, reason_code: reasonCode }),
    }),

  testSeason: () =>
    request<{ loaded: boolean; name?: string; inputs?: string[]; runs?: number; plan?: Record<string, unknown> }>(
      "/admin/test-season",
    ),

  loadTestSeason: () =>
    request<{ loaded: boolean; created: boolean; runs: number; name: string }>("/admin/test-season", { method: "POST" }),

  deleteTestSeason: (confirm: boolean) =>
    request<{ deleted: boolean; message: string }>("/admin/test-season", {
      method: "DELETE",
      body: JSON.stringify({ confirm }),
    }),

  hero: () =>
    request<{ photos: { id: string; file: string; credit: string; source: string; enabled: boolean }[] }>("/admin/hero"),

  saveHero: (photos: { id: string; enabled: boolean; credit: string }[]) =>
    request<{ saved: boolean; photos: { id: string; file: string; credit: string; source: string; enabled: boolean }[] }>(
      "/admin/hero",
      { method: "PUT", body: JSON.stringify({ photos }) },
    ),

  prescribe: (name: string) =>
    request<FixturePrescription>("/fixtures/prescribe", { method: "POST", body: JSON.stringify({ name }) }),

  plannedRows: () => request<{ rows: PlannedRow[] }>("/fixtures/planned"),

  ledger: () => request<LedgerBody>("/fixtures/ledger"),

  goalFixture: () => request<Record<string, unknown>>("/fixtures/goal"),

  stretch: () => request<StretchState>("/stretch"),

  stretchComplete: (routineId: string, done: boolean) =>
    request<StretchState>("/stretch/completions", {
      method: "POST",
      body: JSON.stringify({ routine_id: routineId, done }),
    }),

  stretchSpot: (region: string, severity: string) =>
    request<StretchState>("/stretch/spots", {
      method: "POST",
      body: JSON.stringify({ region, severity }),
    }),

  stretchCheckIn: (region: string, still: boolean) =>
    request<StretchState>(`/stretch/spots/${encodeURIComponent(region)}/check-in`, {
      method: "POST",
      body: JSON.stringify({ still }),
    }),

  stretchClear: (region: string) =>
    request<StretchState>(`/stretch/spots/${encodeURIComponent(region)}`, { method: "DELETE" }),

  core: () => request<CoreState>("/core"),

  coreComplete: (done: boolean) =>
    request<CoreState>("/core/completions", {
      method: "POST",
      body: JSON.stringify({ done }),
    }),

  foam: () => request<FoamState>("/foam"),

  foamComplete: (done: boolean) =>
    request<FoamState>("/foam/completions", {
      method: "POST",
      body: JSON.stringify({ done }),
    }),

  injury: () => request<InjuryState>("/injury"),

  injurySelect: (areaId: string) =>
    request<InjuryState>("/injury/areas", {
      method: "POST",
      body: JSON.stringify({ area_id: areaId }),
    }),

  injuryClear: (areaId: string) =>
    request<InjuryState>(`/injury/areas/${encodeURIComponent(areaId)}`, { method: "DELETE" }),

  injuryStepBack: (areaId: string) =>
    request<InjuryState>(`/injury/areas/${encodeURIComponent(areaId)}/step-back`, { method: "POST" }),

  injuryCheckIn: (areaId: string) =>
    request<InjuryState>(`/injury/areas/${encodeURIComponent(areaId)}/check-in`, { method: "POST" }),

  injuryComplete: (blockId: string, done: boolean) =>
    request<InjuryState>("/injury/completions", {
      method: "POST",
      body: JSON.stringify({ block_id: blockId, done }),
    }),

  injurySummary: (start: string, end: string) =>
    request<WorkSummary>(`/injury/summary?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`),

  coreSummary: (start: string, end: string) =>
    request<WorkSummary>(`/core/summary?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`),

  foamSummary: (start: string, end: string) =>
    request<WorkSummary>(`/foam/summary?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`),

  support: (day?: string) =>
    request<SupportState>(day ? `/support?day=${encodeURIComponent(day)}` : "/support"),

  supportLog: (body: SupportWrite) =>
    request<SupportState>("/support", { method: "POST", body: JSON.stringify(body) }),

  bike: (day: string) => request<BikeOffer>(`/bike?day=${encodeURIComponent(day)}`),

  bikeWeek: (start: string, end: string) =>
    request<BikeWeek>(`/bike/week?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`),

  bikeSave: (body: { date: string; swap?: boolean; minutes?: number; distance_m?: number | null; avg_hr?: number | null }) =>
    request<BikeOffer>("/bike", { method: "POST", body: JSON.stringify(body) }),

  teamMine: () => request<TeamMine>("/teams/mine"),

  teamHome: () => request<AthleteTeam>("/teams/mine"),

  teamRoster: (teamId: string) => request<CoachRoster>(`/teams/${encodeURIComponent(teamId)}/roster`),

  teamAthlete: (teamId: string, athleteId: string) =>
    request<CoachAthlete>(`/teams/${encodeURIComponent(teamId)}/athletes/${encodeURIComponent(athleteId)}`),

  createTeam: () =>
    request<{ team_id: string; reason_code: string }>("/teams", {
      method: "POST",
      body: JSON.stringify({ adult: true }),
    }),

  issueInvite: (teamId: string) =>
    request<TeamInvite>(`/teams/${encodeURIComponent(teamId)}/invites`, { method: "POST" }),

  joinTeam: (body: JoinTeamBody) =>
    request<{ team_id: string; status: string; share: StoredShare; reason_code: string }>("/teams/join", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  saveTeamShare: (share: Partial<StoredShare>) =>
    request<{ team_id: string; share: StoredShare; reason_code: string }>("/teams/mine/share", {
      method: "PATCH",
      body: JSON.stringify(share),
    }),

  leaveTeam: () =>
    request<{ team_id: string; status: string; reason_code: string }>("/teams/mine/leave", { method: "POST" }),

  acceptProposal: (id: string) =>
    request<{ id: string; status: string; reason_code: string }>(
      `/teams/mine/events/${encodeURIComponent(id)}/accept`,
      { method: "POST", body: JSON.stringify({}) },
    ),

  declineProposal: (id: string) =>
    request<{ id: string; status: string; reason_code: string }>(
      `/teams/mine/events/${encodeURIComponent(id)}/decline`,
      { method: "POST", body: JSON.stringify({}) },
    ),

  completeExercise: (id: string) =>
    request<{ id: string; assignment_id: string; reason_code: string }>(
      `/teams/mine/exercises/${encodeURIComponent(id)}/complete`,
      { method: "POST", body: JSON.stringify({}) },
    ),

  placeExercises: (teamId: string, body: ExerciseWrite) =>
    request<{ exercises: unknown[]; reason_code: string }>(`/teams/${encodeURIComponent(teamId)}/exercises`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  placeEvent: (teamId: string, body: EventWrite) =>
    request<{ event: unknown; reason_code: string }>(`/teams/${encodeURIComponent(teamId)}/events`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  allowedWorkouts: (teamId: string, athleteId: string, day: string) =>
    request<{ date: string; phase: number | null; workouts: string[]; reason_code: string }>(
      `/teams/${encodeURIComponent(teamId)}/athletes/${encodeURIComponent(athleteId)}/days/${encodeURIComponent(day)}/allowed-workouts`,
    ),

  lockSession: (teamId: string, athleteId: string, day: string, templateId: string) =>
    request<{ date: string; template_id: string; locked: boolean; reason_code: string }>(
      `/teams/${encodeURIComponent(teamId)}/athletes/${encodeURIComponent(athleteId)}/days/${encodeURIComponent(day)}/session`,
      { method: "POST", body: JSON.stringify({ template_id: templateId }) },
    ),

  unlockSession: (teamId: string, athleteId: string, day: string) =>
    request<{ date: string; template_id: string; locked: boolean; reason_code: string }>(
      `/teams/${encodeURIComponent(teamId)}/athletes/${encodeURIComponent(athleteId)}/days/${encodeURIComponent(day)}/session`,
      { method: "DELETE" },
    ),

  quickCheck: (answer: "legs" | "sleep" | "sick" | "fine") =>
    request<{
      ok?: boolean;
      changed?: boolean;
      reason_code?: string;
      date?: string | null;
      template_id?: string | null;
      from_template?: string | null;
      offer?: { reason_code?: string; to?: string; day_of_week?: string } | null;
      pace_line?: string | null;
    }>("/quick-check", { method: "POST", body: JSON.stringify({ answer }) }),

  quickCheckReset: () =>
    request<{ ok?: boolean }>("/quick-check", { method: "POST", body: JSON.stringify({ reset: true }) }),

  intervalsCallback: (code: string, state: string, error: string) => {
    const params = new URLSearchParams();
    if (code) params.set("code", code);
    if (state) params.set("state", state);
    if (error) params.set("error", error);
    const text = params.toString();
    return request<{ connected?: boolean }>(text ? `/intervals/callback?${text}` : "/intervals/callback", {
      referrerPolicy: "no-referrer",
      cache: "no-store",
    });
  },
};

export const SESSION_STUCK =
  "You're signed in, but this browser didn't keep the session. Allow cookies for riorunning.com and try again.";

export type SessionView = {
  athlete: Athlete | null;
  status: "in" | "out" | "unreachable";
};

function sessionFromError(error: unknown): SessionView {
  if (error instanceof ApiError && (error.status === 0 || isWakeStatus(error.status))) {
    return { athlete: null, status: "unreachable" };
  }
  return { athlete: null, status: "out" };
}

function isAthlete(body: SessionProbe): boolean {
  return typeof body.email === "string" && body.email.length > 0;
}

/** A signed-out probe is 200. A timeout or a gateway error means the host is still waking. */
export async function refreshSession(): Promise<SessionView> {
  try {
    const body = await api.authSession();
    if (signedOutProbe(body)) return { athlete: null, status: "out" };
    if (isAthlete(body)) return { athlete: body, status: "in" };
  } catch (error) {
    // A missing route falls through. A wake or a real failure does not.
    if (!(error instanceof ApiError) || error.status !== 404) return sessionFromError(error);
  }
  // Stubs that only implement /auth/me, including an empty 200 for every other path.
  try {
    const athlete = await api.me();
    return { athlete, status: "in" };
  } catch (error) {
    return sessionFromError(error);
  }
}

/** The sign-in screen stays put when the cookie did not become a session. */
export function afterSignIn(athlete: Athlete | null): string | null {
  if (athlete == null) return SESSION_STUCK;
  return null;
}

/** GET /seasons/current/recap. A phase from 1 to 8 selects the block. Omitted uses the server's phase. */
export function seasonRecap(phase?: number) {
  const query = typeof phase === "number" && phase >= 1 && phase <= 8 ? `?phase=${phase}` : "";
  return request<import("./types").RecapReport>(`/seasons/current/recap${query}`);
}
