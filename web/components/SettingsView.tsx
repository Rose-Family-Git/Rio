"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Expander } from "./Expander";
import { Toast } from "./Toast";
import { SecretField } from "./SecretField";
import { Footer } from "./Footer";
import { Nav } from "./Nav";
import { RequireUser } from "./RequireUser";
import { HeartRateSettings } from "./HeartRateForm";
import { HrConsentPanel } from "./HrConsentPanel";
import { IntervalsPanel } from "./IntervalsPanel";
import { UploadRuns } from "./UploadRuns";
import { ProfileView } from "./ProfileView";
import { INTERVALS_DISCONNECT, INTERVALS_PERMISSION } from "@/lib/intervals-permission";
import type { IntervalsProbe } from "@/lib/activity-source";
import { intervalsProbe } from "@/lib/intervals-client";
import { ApiError, api, isSignedOut, termsRequired } from "@/lib/api";
import { useLoadDeadline } from "@/lib/skeleton";
import { useAuth } from "@/lib/auth";
import { STAGGER_HOLD_MS } from "@/lib/motion";
import { VIS15, settingsSubmitClass } from "@/lib/vis-15";
import {
  sectionFromHash,
  settingsTabs,
  tabFromHash,
  tabHash,
  type SettingsTabId,
} from "@/lib/settings-tabs";
import { applyTheme, type ThemePref } from "@/lib/theme";
import {
  APP_VERSION,
  browserClearNote,
  downloadText,
  nameNote,
  normalizeName,
  seasonFile,
  TIME_ZONES,
  zoneOptions,
} from "@/lib/settings";
import type { Athlete } from "@/lib/types";
import { KEEP_REVIEW_LABEL, KEEP_REVIEW_NOTE } from "@/lib/review-privacy";
import { USERNAME_HINT, usernameProblem } from "@/lib/username";
import { ErrorText, LoadError } from "./ErrorText";
import "./vis-15.css";
import { YourTeam } from "./YourTeam";

type Pace = "mi" | "km";
type StartOn = "today" | "sunday";
type Dates = "iso" | "short";

function hubWarning(hub: IntervalsProbe | null): string {
  if (!hub || hub.configured !== true) return "";
  const extra = hub as IntervalsProbe & { stravaOnly?: boolean; warning?: string };
  if (extra.stravaOnly !== true || typeof extra.warning !== "string") return "";
  return extra.warning;
}

function SettingsTabs({
  tabs,
  current,
  onChange,
}: {
  tabs: ReturnType<typeof settingsTabs>;
  current: SettingsTabId;
  onChange: (tab: SettingsTabId) => void;
}) {
  function move(delta: number) {
    const index = tabs.findIndex((tab) => tab.id === current);
    const next = tabs[(index + delta + tabs.length) % tabs.length];
    if (!next) return;
    onChange(next.id);
    window.requestAnimationFrame(() => {
      document.getElementById(`settings-tab-${next.id}`)?.focus();
    });
  }
  return (
    <div className="rio-settings-index" role="tablist" aria-label="Settings sections">
      {tabs.map((tab) => {
        const selected = current === tab.id;
        return (
          <button
            key={tab.id}
            type="button"
            role="tab"
            id={`settings-tab-${tab.id}`}
            aria-selected={selected}
            aria-controls={`settings-panel-${tab.id}`}
            aria-current={selected ? "true" : undefined}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(tab.id)}
            onKeyDown={(event) => {
              if (event.key === "ArrowRight" || event.key === "ArrowDown") {
                event.preventDefault();
                move(1);
              } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
                event.preventDefault();
                move(-1);
              } else if (event.key === "Home") {
                event.preventDefault();
                onChange(tabs[0].id);
                window.requestAnimationFrame(() => {
                  document.getElementById(`settings-tab-${tabs[0].id}`)?.focus();
                });
              } else if (event.key === "End") {
                event.preventDefault();
                const last = tabs[tabs.length - 1];
                onChange(last.id);
                window.requestAnimationFrame(() => {
                  document.getElementById(`settings-tab-${last.id}`)?.focus();
                });
              }
            }}
          >
            {tab.label}
          </button>
        );
      })}
    </div>
  );
}

export function SettingsView({ teams = false }: { teams?: boolean }) {
  return (
    <RequireUser title="Settings" pageClass="page-settings">
      <SettingsBody teams={teams} />
    </RequireUser>
  );
}

function SettingsBody({ teams }: { teams: boolean }) {
  const router = useRouter();
  const { athlete, status, refresh, signOut } = useAuth();
  const statusRef = useRef(status);
  useEffect(() => {
    statusRef.current = status;
  }, [status]);
  const [arm, setArm] = useState(false);
  const [rise, setRise] = useState(false);
  const [seeded, setSeeded] = useState(false);
  const [problem, setProblem] = useState("");
  const [note, setNote] = useState("");
  const [name, setName] = useState("");
  const [handle, setHandle] = useState("");
  const [storedHandle, setStoredHandle] = useState("");
  const [canChangeHandle, setCanChangeHandle] = useState(true);
  const [nextChange, setNextChange] = useState<string | null>(null);
  const [handleProblem, setHandleProblem] = useState("");
  const [preferred, setPreferred] = useState("");
  const [zone, setZone] = useState("UTC");
  const [pace, setPace] = useState<Pace>("mi");
  const [noWatch, setNoWatch] = useState(false);
  const [startOn, setStartOn] = useState<StartOn>("today");
  const [showIds, setShowIds] = useState(false);
  const [compact, setCompact] = useState(false);
  const [dates, setDates] = useState<Dates>("short");
  const [theme, setTheme] = useState<ThemePref>("system");
  const [confirmAdapt, setConfirmAdapt] = useState(false);
  const [weeklyEmail, setWeeklyEmail] = useState(false);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [nextEmail, setNextEmail] = useState("");
  const [emailPassword, setEmailPassword] = useState("");
  const [clearMarksOk, setClearMarksOk] = useState(false);
  const [resetOk, setResetOk] = useState(false);
  const [deleteOk, setDeleteOk] = useState(false);
  const [keepReview, setKeepReview] = useState(false);
  const [deleteEmail, setDeleteEmail] = useState("");
  const [deletePassword, setDeletePassword] = useState("");
  const [clearOk, setClearOk] = useState(false);
  const [hasSeason, setHasSeason] = useState<boolean | null>(null);
  const [seasonTimedOut, setSeasonTimedOut] = useState(false);
  const [seasonAttempt, setSeasonAttempt] = useState(0);
  const [busy, setBusy] = useState(false);
  const [choiceSaved, setChoiceSaved] = useState(false);
  const [hub, setHub] = useState<IntervalsProbe | null>(null);
  const [tab, setTab] = useState<SettingsTabId>("account");
  const [section, setSection] = useState("");
  const choiceTimer = useRef(0);
  const showIntervals = athlete?.intervals_configured === false ? false : hub?.configured === true;
  const tabs = useMemo(() => settingsTabs(showIntervals), [showIntervals]);

  function flashChoice() {
    setChoiceSaved(true);
    window.clearTimeout(choiceTimer.current);
    choiceTimer.current = window.setTimeout(() => setChoiceSaved(false), 1600);
  }

  useEffect(() => () => window.clearTimeout(choiceTimer.current), []);

  useEffect(() => {
    if (athlete?.intervals_configured === false) return;
    let live = true;
    intervalsProbe()
      .then((probe) => {
        if (live) setHub(probe);
      })
      .catch(() => {
        if (live) setHub({ configured: false });
      });
    return () => {
      live = false;
    };
  }, [athlete?.intervals_configured]);

  useEffect(() => {
    function applyHash() {
      const hash = window.location.hash;
      if (!hash) return;
      setTab(tabFromHash(hash, showIntervals));
      setSection(sectionFromHash(hash));
    }
    applyHash();
    window.addEventListener("hashchange", applyHash);
    return () => window.removeEventListener("hashchange", applyHash);
  }, [showIntervals]);

  function chooseTab(next: SettingsTabId) {
    setTab(next);
    setSection(tabHash(next));
    const hash = `#${tabHash(next)}`;
    if (window.location.hash !== hash) window.history.replaceState(null, "", hash);
  }

  useEffect(() => {
    const key = "rio-motion-page";
    const first = window.sessionStorage.getItem(key) !== "settings";
    window.sessionStorage.setItem(key, "settings");
    if (first) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setArm(true);
    }
  }, []);

  useEffect(() => {
    if (!arm) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setRise(true);
    const timer = window.setTimeout(() => setRise(false), STAGGER_HOLD_MS);
    return () => window.clearTimeout(timer);
  }, [arm]);

  useEffect(() => {
    let live = true;
    api
      .username()
      .then((state) => {
        if (!live) return;
        setHandle(state.username || "");
        setStoredHandle(state.username || "");
        setCanChangeHandle(state.can_change !== false);
        setNextChange(state.next_change_on);
      })
      .catch(() => {
        /* Settings still opens. The next save can try the handle again. */
      });
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    let live = true;
    api
      .currentSeason()
      .then((season) => {
        if (!live) return;
        setSeasonTimedOut(false);
        setHasSeason(season != null);
      })
      .catch((caught) => {
        if (!live) return;
        if (isSignedOut(caught) && statusRef.current !== "in") return;
        if (termsRequired(caught)) return;
        setSeasonTimedOut(false);
        setHasSeason(false);
        setProblem(caught instanceof ApiError ? caught.message : "This account could not be opened.");
      });
    return () => {
      live = false;
    };
  }, [seasonAttempt]);

  const expireAthlete = useCallback(() => {
    setProblem("This account could not be opened.");
  }, []);
  useLoadDeadline(!athlete, expireAthlete);
  const expireSeason = useCallback(() => {
    setSeasonTimedOut(true);
    setProblem("This account could not be opened.");
  }, []);
  useLoadDeadline(hasSeason === null && !seasonTimedOut, expireSeason);
  const retrySeason = useCallback(() => {
    setSeasonTimedOut(false);
    setProblem("");
    setHasSeason(null);
    setSeasonAttempt((value) => value + 1);
  }, []);

  useEffect(() => {
    if (!athlete || seeded) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setName(athlete.display_name || "");
    setPreferred(String(athlete.prefs.preferred || ""));
    setZone(String(athlete.prefs.timezone || "UTC"));
    setPace(athlete.prefs.pace_units === "km" ? "km" : "mi");
    setNoWatch(athlete.prefs.no_watch === true);
    setStartOn(athlete.prefs.start_date === "sunday" ? "sunday" : "today");
    setShowIds(athlete.prefs.show_ids === true);
    setCompact(athlete.prefs.compact === true);
    setDates(athlete.prefs.date_format === "iso" ? "iso" : "short");
    setTheme(athlete.prefs.theme === "light" || athlete.prefs.theme === "dark" ? athlete.prefs.theme : "system");
    setConfirmAdapt(athlete.prefs.confirm_adapt === true);
    setWeeklyEmail(athlete.prefs.weekly_email === true);
    setSeeded(true);
  }, [athlete, seeded]);

  useEffect(() => {
    if (!athlete || athlete.role === "admin" || athlete.prefs.show_ids !== true) return;
    let live = true;
    api
      .patchSettings({ show_ids: false })
      .then(() => {
        if (live) return refresh();
        return null;
      })
      .catch(() => {
        /* The toggle stays hidden. The next save can try again. */
      });
    return () => {
      live = false;
    };
  }, [athlete, refresh]);

  if (!athlete) {
    return (
      <div className={`page-settings rio-v3 ${VIS15}`}>
        <Nav />
        <main>
          <header className="rio-hero">
            <h1>Settings</h1>
          </header>
          {problem ? (
            <LoadError message={problem} onRetry={() => window.location.reload()} />
          ) : (
            <p className="rio-wait">Loading</p>
          )}
        </main>
      </div>
    );
  }

  const user = athlete;
  const hosted = user.kind === "hosted";
  const admin = user.role === "admin";
  const zones = zoneOptions(zone);
  const clearNote = browserClearNote(athlete.kind);

  async function save(patch: Record<string, unknown>): Promise<Athlete | null> {
    setProblem("");
    try {
      const saved = await api.patchSettings(patch);
      await refresh();
      return saved;
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "This account could not be saved.");
      return null;
    }
  }

  async function commitHandle() {
    if (storedHandle && !canChangeHandle) return;
    const problem = usernameProblem(handle);
    if (problem) {
      setHandleProblem(problem);
      return;
    }
    const next = handle.trim().toLowerCase();
    if (next === storedHandle) {
      setHandle(next);
      setHandleProblem("");
      return;
    }
    setHandleProblem("");
    try {
      const saved = await api.saveUsername(handle.trim());
      setHandle(saved.username || next);
      setStoredHandle(saved.username || next);
      setCanChangeHandle(saved.can_change !== false);
      setNextChange(saved.next_change_on ?? null);
    } catch (caught) {
      setHandleProblem(caught instanceof ApiError ? caught.message : "That username is not available.");
    }
  }

  async function commitName() {
    const stored = athlete?.display_name || "";
    const cleaned = normalizeName(name);
    if (!cleaned) {
      if (name.trim() || stored) setProblem("Enter a name.");
      return;
    }
    setName(cleaned);
    if (cleaned === stored) return;
    const saved = await save({ display_name: cleaned });
    if (saved) setName(saved.display_name || cleaned);
  }

  async function commitPreferred() {
    const stored = String(athlete?.prefs.preferred || "");
    if (!preferred.trim()) {
      setPreferred("");
      if (!stored) return;
      const saved = await save({ preferred: "" });
      if (saved) setPreferred("");
      return;
    }
    const cleaned = normalizeName(preferred);
    if (!cleaned) {
      setProblem("Use a name of up to 40 characters.");
      return;
    }
    setPreferred(cleaned);
    if (cleaned === stored) return;
    const saved = await save({ preferred: cleaned });
    if (saved) setPreferred(String(saved.prefs.preferred || ""));
  }

  async function commitZone(next: string) {
    const previous = zone;
    setZone(next);
    if (!(TIME_ZONES as readonly string[]).includes(next)) return;
    if (next === String(athlete?.prefs.timezone || "")) return;
    const saved = await save({ timezone: next });
    if (!saved) setZone(previous);
    else setZone(String(saved.prefs.timezone || next));
  }

  async function commitTheme(next: ThemePref) {
    const previous = theme;
    setTheme(next);
    applyTheme(next, true);
    const saved = await save({ theme: next });
    if (!saved) {
      setTheme(previous);
      applyTheme(previous, true);
      return;
    }
    const stored = saved.prefs.theme;
    setTheme(stored === "light" || stored === "dark" || stored === "system" ? stored : next);
    flashChoice();
  }

  async function commitPace(next: Pace) {
    const previous = pace;
    setPace(next);
    const saved = await save({ pace_units: next });
    if (!saved) setPace(previous);
    else flashChoice();
  }

  async function commitNoWatch(next: boolean) {
    setNoWatch(next);
    const saved = await save({ no_watch: next });
    if (!saved) setNoWatch(!next);
  }

  async function commitStart(next: StartOn) {
    const previous = startOn;
    setStartOn(next);
    const saved = await save({ start_date: next });
    if (!saved) setStartOn(previous);
    else flashChoice();
  }

  async function commitIds(next: boolean) {
    setShowIds(next);
    const saved = await save({ show_ids: next });
    if (!saved) setShowIds(!next);
  }

  async function commitCompact(next: boolean) {
    setCompact(next);
    const saved = await save({ compact: next });
    if (!saved) setCompact(!next);
  }

  async function commitDates(next: Dates) {
    const previous = dates;
    setDates(next);
    const saved = await save({ date_format: next });
    if (!saved) setDates(previous);
    else flashChoice();
  }

  async function commitConfirm(next: boolean) {
    setConfirmAdapt(next);
    const saved = await save({ confirm_adapt: next });
    if (!saved) setConfirmAdapt(!next);
  }

  async function commitWeeklyEmail(next: boolean) {
    setWeeklyEmail(next);
    const saved = await save({ weekly_email: next });
    if (!saved) setWeeklyEmail(!next);
  }

  async function showIntro() {
    setProblem("");
    setNote("");
    try {
      await api.patchSettings({ intro_seen: false });
      await refresh();
      router.push("/intro");
    } catch (caught) {
      setProblem(
        caught instanceof ApiError ? caught.message : "The intro guide could not be saved. It will show again next time.",
      );
    }
  }

  async function changePassword(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setProblem("");
    setNote("");
    try {
      const saved = await api.changePassword(currentPassword, newPassword);
      setCurrentPassword("");
      setNewPassword("");
      setNote(saved.message || "Password updated.");
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "This session could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  async function changeEmail(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setProblem("");
    setNote("");
    try {
      const saved = await api.changeEmail(nextEmail, emailPassword);
      setNextEmail("");
      setEmailPassword("");
      setNote(saved.message || "Email updated.");
      await refresh();
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "This account could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  async function exportSeason() {
    setProblem("");
    setNote("");
    if (hasSeason === false) {
      setProblem("Generate a season on Start.");
      return;
    }
    try {
      const season = await api.currentSeason();
      if (!season) {
        setHasSeason(false);
        setProblem("Generate a season on Start.");
        return;
      }
      downloadText("rio-season.json", seasonFile(season));
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "This account could not be opened.");
    }
  }

  async function clearMarks() {
    setNote("");
    if (!clearMarksOk) {
      setProblem("Confirm to clear marks and actuals.");
      return;
    }
    if (hasSeason === false) {
      setProblem("Generate a season on Start.");
      return;
    }
    setBusy(true);
    setProblem("");
    try {
      const season = await api.currentSeason();
      if (!season) {
        setHasSeason(false);
        setProblem("Generate a season on Start.");
        return;
      }
      await api.clearMarks();
      setNote("Marks and actuals are cleared.");
      setClearMarksOk(false);
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "This account could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  async function resetPlan() {
    setNote("");
    if (!resetOk) {
      setProblem("Confirm to reset the plan.");
      return;
    }
    setBusy(true);
    setProblem("");
    try {
      await api.resetPlan();
      router.push("/start");
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "This account could not be saved.");
      setBusy(false);
    }
  }

  async function deleteAccount() {
    setNote("");
    if (!deleteOk) {
      setProblem("Confirm to delete this account.");
      return;
    }
    if (!hosted) {
      const typed = deleteEmail.trim().toLowerCase();
      if (typed !== user.email.trim().toLowerCase()) {
        setProblem("Confirm with your email to delete this account.");
        return;
      }
    }
    setBusy(true);
    setProblem("");
    try {
      await api.deleteAccount(
        hosted
          ? { confirm: true, keep_review: keepReview }
          : { confirm: true, email: deleteEmail.trim(), password: deletePassword },
      );
      await signOut();
      router.replace("/sign-in");
      router.refresh();
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "This account could not be saved.");
      setBusy(false);
    }
  }

  async function clearBrowser() {
    setNote("");
    if (!clearOk) {
      setProblem("Confirm to clear local data.");
      return;
    }
    setBusy(true);
    try {
      window.localStorage.clear();
      window.sessionStorage.clear();
    } catch {
      /* A blocked store still signs this browser out. */
    }
    await signOut();
    router.replace("/");
    router.refresh();
  }

  return (
    <div className={compact ? `page-settings rio-v3 ${VIS15} is-compact` : `page-settings rio-v3 ${VIS15}`}>
      <Toast text={choiceSaved ? "Saved" : ""} />
      <Nav active="More" />
      <main className={rise ? "rio-stagger" : undefined}>
        <header className="rio-hero">
          <h1>Settings</h1>
        </header>
        <div className="rio-settings-layout">
        <SettingsTabs tabs={tabs} current={tab} onChange={chooseTab} />
        <div>
        {seasonTimedOut ? (
          <LoadError message="This account could not be opened." onRetry={retrySeason} />
        ) : problem ? (
          <ErrorText>{problem}</ErrorText>
        ) : null}
        {note ? <p className="rio-settings-note rio-settings-flash">{note}</p> : null}

        {tab === "profile" ? (
        <div role="tabpanel" id="settings-panel-profile" aria-labelledby="settings-tab-profile">
          <ProfileView embedded />
        </div>
        ) : null}

        {tab === "account" ? (
        <div role="tabpanel" id="settings-panel-account" aria-labelledby="settings-tab-account">
        <Expander id="toc-account" title="Account" defaultOpen>
          <label className="rio-stack" htmlFor="settings-username">
            {storedHandle ? "Username" : "Pick a username"}
            <input
              id="settings-username"
              value={handle}
              autoComplete="username"
              disabled={storedHandle !== "" && !canChangeHandle}
              onChange={(event) => setHandle(event.target.value)}
              onBlur={() => void commitHandle()}
            />
          </label>
          {handleProblem ? <ErrorText>{handleProblem}</ErrorText> : null}
          <p className="rio-settings-note">
            {storedHandle && !canChangeHandle && nextChange
              ? `You can change your username again on ${nextChange}.`
              : USERNAME_HINT}
          </p>
          <label className="rio-stack" htmlFor="settings-name">
            Name
            <input
              id="settings-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              onBlur={() => void commitName()}
            />
          </label>
          <p className="rio-settings-note">{nameNote(user.kind)} Your name is not shown.</p>
          <label className="rio-stack" htmlFor="settings-preferred">
            Preferred name / nickname
            <input
              id="settings-preferred"
              value={preferred}
              onChange={(event) => setPreferred(event.target.value)}
              onBlur={() => void commitPreferred()}
            />
          </label>
          <label className="rio-stack" htmlFor="settings-email">
            Email
            <input id="settings-email" value={user.email} disabled />
          </label>
          <label className="rio-stack" htmlFor="settings-timezone">
            Time zone
            <select id="settings-timezone" value={zones.includes(zone) ? zone : zones[0]} onChange={(event) => void commitZone(event.target.value)}>
              {zones.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>
          <form onSubmit={changePassword} noValidate>
            <label className="rio-stack" htmlFor="settings-current-password">
              Current password
              <SecretField
                id="settings-current-password"
                autoComplete="current-password"
                value={currentPassword}
                onChange={setCurrentPassword}
              />
            </label>
            <label className="rio-stack" htmlFor="settings-new-password">
              New password
              <SecretField
                id="settings-new-password"
                autoComplete="new-password"
                value={newPassword}
                onChange={setNewPassword}
              />
            </label>
            <button className={settingsSubmitClass("password")} type="submit" disabled={busy}>
              Change password
            </button>
          </form>
          <p className="rio-settings-logout">
            <button
              type="button"
              className="rio-logout"
              onClick={() => {
                void signOut().then(() => {
                  router.replace("/sign-in");
                  router.refresh();
                });
              }}
            >
              Log out
            </button>
          </p>
        </Expander>

        {/* Your team stays on the Account tab when teams are on. */}
        <YourTeam teams={teams} />
        </div>
        ) : null}

        {tab === "training" ? (
        <div role="tabpanel" id="settings-panel-training" aria-labelledby="settings-tab-training">
        <Expander id="toc-logging" title="Logging" defaultOpen={section !== "toc-heart-rate" && section !== "toc-preferences"}>
          <label className="rio-toggle">
            <input type="checkbox" checked={noWatch} onChange={(event) => void commitNoWatch(event.target.checked)} />
            {"I don't use a watch"}
          </label>
          <p className="rio-settings-note">Complete workouts with Done instead of entering splits.</p>
          <UploadRuns />
        </Expander>

        <Expander id="toc-heart-rate" title="Heart rate" defaultOpen={section === "toc-heart-rate"}>
          <HeartRateSettings />
        </Expander>

        <Expander id="toc-preferences" title="Preferences" defaultOpen={section === "toc-preferences"}>
          <fieldset className="rio-choice-set">
            <legend>Appearance</legend>
            <div className="rio-appearance" role="presentation">
              {(["light", "dark", "system"] as const).map((value) => (
                <label key={value}>
                  <input
                    type="radio"
                    name="settings-theme"
                    value={value}
                    checked={theme === value}
                    onChange={() => void commitTheme(value)}
                  />
                  {value === "light" ? "Light" : value === "dark" ? "Dark" : "System"}
                </label>
              ))}
            </div>
          </fieldset>
          <fieldset className="rio-choice-set">
            <legend>Pace units</legend>
            <div className="rio-segments">
              <label>
                <input type="radio" name="settings-pace" checked={pace === "mi"} onChange={() => void commitPace("mi")} /> per mile
              </label>
              <label>
                <input type="radio" name="settings-pace" checked={pace === "km"} onChange={() => void commitPace("km")} /> per km
              </label>
            </div>
          </fieldset>
          <p className="rio-settings-note">Distances and paces on Activity, Home, and Plan use this. Reps stay in meters.</p>
          <button type="button" className="rio-settings-button" onClick={() => void showIntro()}>
            Show intro guide
          </button>
          <div hidden>
            <span>Metric</span>
            <span>Imperial</span>
            <span>Dark</span>
            <span>Notifications</span>
            <span>Workout reminders</span>
            <span>Weekly recap</span>
            <span>Placeholder. Nothing is sent.</span>
          </div>
          <fieldset className="rio-choice-set">
            <legend>Default start date</legend>
            <div className="rio-segments">
              <label>
                <input type="radio" name="settings-start" checked={startOn === "today"} onChange={() => void commitStart("today")} /> Today
              </label>
              <label>
                <input type="radio" name="settings-start" checked={startOn === "sunday"} onChange={() => void commitStart("sunday")} /> Next Sunday
              </label>
            </div>
          </fieldset>
          <p className="rio-settings-note">Next Sunday starts the training week.</p>
          {admin ? (
            <label className="rio-toggle">
              <input type="checkbox" checked={showIds} onChange={(event) => void commitIds(event.target.checked)} />
              Show template ids
            </label>
          ) : null}
          <label className="rio-toggle">
            <input type="checkbox" checked={compact} onChange={(event) => void commitCompact(event.target.checked)} />
            Compact mode
          </label>
          <fieldset className="rio-choice-set">
            <legend>Date format</legend>
            <div className="rio-segments">
              <label>
                <input type="radio" name="settings-dates" checked={dates === "iso"} onChange={() => void commitDates("iso")} /> ISO
              </label>
              <label>
                <input type="radio" name="settings-dates" checked={dates === "short"} onChange={() => void commitDates("short")} /> Short
              </label>
            </div>
          </fieldset>
          <label className="rio-toggle">
            <input type="checkbox" checked={confirmAdapt} onChange={(event) => void commitConfirm(event.target.checked)} />
            Ask me before a timed run changes later weeks
          </label>
        </Expander>
        </div>
        ) : null}

        {tab === "data" ? (
        <div role="tabpanel" id="settings-panel-data" aria-labelledby="settings-tab-data">
        <Expander id="toc-data" title="Data" defaultOpen={section !== "toc-email" && section !== "toc-privacy" && section !== "toc-about" && section !== "toc-danger-zone"}>
          {hasSeason ? (
            <button type="button" className="rio-settings-button" onClick={() => void exportSeason()}>
              Export season as JSON
            </button>
          ) : seasonTimedOut ? null : hasSeason === false ? (
            <p className="rio-settings-note">Generate a season on Start.</p>
          ) : (
            <p className="rio-wait">Loading</p>
          )}
        </Expander>

        <Expander id="toc-email" title="Email" defaultOpen={section === "toc-email"}>
          <label className="rio-toggle">
            <input
              type="checkbox"
              checked={weeklyEmail}
              onChange={(event) => void commitWeeklyEmail(event.target.checked)}
            />
            Weekly email
          </label>
          <p className="rio-settings-note">Off by default. One click in the mail turns it off.</p>
          <form onSubmit={changeEmail} noValidate>
            <label className="rio-stack" htmlFor="settings-new-email">
              New email
              <input
                id="settings-new-email"
                type="email"
                autoComplete="email"
                value={nextEmail}
                onChange={(event) => setNextEmail(event.target.value)}
              />
            </label>
            <label className="rio-stack" htmlFor="settings-email-password">
              Password
              <SecretField
                id="settings-email-password"
                autoComplete="current-password"
                value={emailPassword}
                onChange={setEmailPassword}
              />
            </label>
            <button className={settingsSubmitClass("email")} type="submit" disabled={busy}>
              Change email
            </button>
          </form>
        </Expander>

        <Expander id="toc-privacy" title="Privacy" defaultOpen={section === "toc-privacy"}>
          <p className="rio-settings-note">{clearNote}</p>
          <HrConsentPanel />
        </Expander>

        <p className="rio-settings-note">RIO {APP_VERSION}</p>

        <p className="rio-danger-kicker">Danger zone</p>
        <p className="rio-settings-note">
          Reset the plan, delete this account, or clear this browser. These sit apart from the settings above.
        </p>
        <Expander id="toc-danger-zone" title="Danger zone" className="rio-expander-danger" defaultOpen={section === "toc-danger-zone"}>
          <p className="rio-mark-label">Data</p>
          <label className="rio-check">
            <input type="checkbox" checked={clearMarksOk} onChange={(event) => setClearMarksOk(event.target.checked)} />
            Confirm clear
          </label>
          <button type="button" className="rio-danger-button" disabled={busy} onClick={() => void clearMarks()}>
            Clear all marks / actuals
          </button>
          <label className="rio-check">
            <input type="checkbox" checked={resetOk} onChange={(event) => setResetOk(event.target.checked)} />
            Confirm reset
          </label>
          <button type="button" className="rio-danger-button" disabled={busy} onClick={() => void resetPlan()}>
            Reset plan
          </button>
          <p className="rio-settings-note">Reset removes stored seasons. The account stays.</p>
          <p className="rio-mark-label">Delete account</p>
          <p className="rio-settings-kept" aria-hidden="true">
            Delete account
          </p>
          {hosted ? null : (
            <>
              <label className="rio-stack" htmlFor="settings-delete-email">
                Type your email to confirm
                <input
                  id="settings-delete-email"
                  value={deleteEmail}
                  onChange={(event) => setDeleteEmail(event.target.value)}
                />
              </label>
              <label className="rio-stack" htmlFor="settings-delete-password">
                Password
                <SecretField
                  id="settings-delete-password"
                  autoComplete="current-password"
                  value={deletePassword}
                  onChange={setDeletePassword}
                />
              </label>
            </>
          )}
          <label className="rio-check">
            <input type="checkbox" checked={deleteOk} onChange={(event) => setDeleteOk(event.target.checked)} />
            I understand this permanently deletes my season and runs
          </label>
          {hosted ? (
            <>
              <label className="rio-check">
                <input type="checkbox" checked={keepReview} onChange={(event) => setKeepReview(event.target.checked)} />
                {KEEP_REVIEW_LABEL}
              </label>
              <p className="rio-settings-note">{KEEP_REVIEW_NOTE}</p>
            </>
          ) : null}
          <button type="button" className="rio-danger-button" disabled={busy} onClick={() => void deleteAccount()}>
            Delete my account
          </button>
          <p className="rio-mark-label">Privacy</p>
          <label className="rio-check">
            <input type="checkbox" checked={clearOk} onChange={(event) => setClearOk(event.target.checked)} />
            Clear data stored in this browser
          </label>
          <button type="button" className="rio-danger-button" disabled={busy} onClick={() => void clearBrowser()}>
            Clear local data
          </button>
          <p className="rio-settings-note">{clearNote}</p>
        </Expander>
        </div>
        ) : null}

        {tab === "connections" && showIntervals && hub?.configured ? (
          <div role="tabpanel" id="settings-panel-connections" aria-labelledby="settings-tab-connections">
          <Expander id="toc-intervals" title="Intervals.icu" defaultOpen>
            <p className="rio-settings-note">{INTERVALS_PERMISSION}</p>
            <p className="rio-settings-note">{INTERVALS_DISCONNECT}</p>
            <IntervalsPanel
              connected={hub.connected}
              problem={hub.problem}
              warning={hubWarning(hub)}
              onConnected={(connected) => setHub({ configured: true, connected, problem: "" })}
            />
            <p className="rio-settings-note">
              <Link href="/privacy#intervals">Privacy policy</Link>
            </p>
          </Expander>
          </div>
        ) : null}
        </div>
        </div>
        <Footer page="settings" />
      </main>
    </div>
  );
}
