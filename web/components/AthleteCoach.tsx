"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { ApiError, api, previewing } from "@/lib/api";
import {
  coachName,
  exerciseStatus,
  exerciseWords,
  exercisesFrom,
  fromCoachHeading,
  goalRaceLabel,
  raceAddedLabel,
  raceChipLabel,
  readPlanRaces,
  setByLabel,
  shareFooter,
  shortWeekday,
  stripText,
  weekDates,
  type CoachExercise,
  type PlanRace,
  type ShareFlags,
} from "@/lib/athlete-coach";
import { weekSunday } from "@/lib/plan";
import type { TeamMine, TeamProposal } from "@/lib/team";
import { ErrorText } from "./ErrorText";

export type AthleteCoachValue = {
  coach: string;
  races: PlanRace[];
  exercises: CoachExercise[];
  proposals: TeamProposal[];
  share: ShareFlags | null;
  today: string;
  logged: Record<string, true>;
  busy: boolean;
  note: string;
  problem: string;
  accept: (id: string) => Promise<boolean>;
  keep: (id: string) => Promise<boolean>;
  complete: (id: string) => Promise<boolean>;
};

const AthleteCoachContext = createContext<AthleteCoachValue | null>(null);

export function AthleteCoachProvider({ value, children }: { value: AthleteCoachValue; children: ReactNode }) {
  return <AthleteCoachContext.Provider value={value}>{children}</AthleteCoachContext.Provider>;
}

export function useAthleteCoach(): AthleteCoachValue | null {
  return useContext(AthleteCoachContext);
}

/** Membership, proposals, and share. A missing path leaves the plan as it was. */
export function useAthleteTeam(active: boolean) {
  const [team, setTeam] = useState<TeamMine | null>(null);
  const [logged, setLogged] = useState<Record<string, true>>({});
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [problem, setProblem] = useState("");
  const [tick, setTick] = useState(0);

  useEffect(() => {
    if (!active) return;
    let live = true;
    api
      .teamHome()
      .then((body) => {
        if (live) setTeam(body);
      })
      .catch(() => {
        if (live) setTeam(null);
      });
    return () => {
      live = false;
    };
  }, [active, tick]);

  function reload() {
    setTick((value) => value + 1);
  }

  async function accept(id: string) {
    if (previewing() || busy) return false;
    setBusy(true);
    setProblem("");
    setNote("");
    try {
      await api.acceptProposal(id);
      setNote("You accepted the main-race change.");
      reload();
      return true;
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "That proposal could not be saved.");
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function keep(id: string) {
    if (previewing() || busy) return false;
    setBusy(true);
    setProblem("");
    setNote("");
    try {
      await api.declineProposal(id);
      setNote("This plan's goal race stays.");
      reload();
      return true;
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "That proposal could not be saved.");
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function complete(id: string) {
    if (previewing() || busy) return false;
    setBusy(true);
    setProblem("");
    try {
      await api.completeExercise(id);
      setLogged((current) => ({ ...current, [id]: true }));
      return true;
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "That exercise could not be saved.");
      return false;
    } finally {
      setBusy(false);
    }
  }

  return { team, logged, busy, note, problem, accept, keep, complete };
}

export function coachValue(
  team: TeamMine | null,
  races: unknown,
  today: string,
  logged: Record<string, true>,
  busy: boolean,
  note: string,
  problem: string,
  accept: (id: string) => Promise<boolean>,
  keep: (id: string) => Promise<boolean>,
  complete: (id: string) => Promise<boolean>,
): AthleteCoachValue {
  const coach = coachName(team);
  return {
    coach,
    races: readPlanRaces(races),
    exercises: coach ? exercisesFrom(team) : [],
    proposals: coach ? team?.proposals || [] : [],
    share: coach && team?.membership?.share ? team.membership.share : null,
    today,
    logged,
    busy,
    note,
    problem,
    accept,
    keep,
    complete,
  };
}

export function CoachDayLabels({
  templateId,
  date,
  codes,
}: {
  templateId?: string | null;
  date: string;
  codes?: readonly string[] | null;
}) {
  const coach = useAthleteCoach();
  if (!coach) return null;
  const race = coach.races.find((item) => item.date === date) || null;
  const setBy = setByLabel(coach.coach, codes);
  const added = raceAddedLabel(coach.coach, race);
  const goal = goalRaceLabel(templateId, null);
  if (!setBy && !added && !goal) return null;
  return (
    <>
      {setBy ? (
        <p className="rio-coach-label" data-testid="coach-set-by">
          {setBy}
        </p>
      ) : null}
      {added ? (
        <p className="rio-coach-label" data-testid="coach-race-added">
          {added}
        </p>
      ) : null}
      {goal ? (
        <p className="rio-coach-label" data-testid="goal-race">
          {goal}
        </p>
      ) : null}
    </>
  );
}

export function WeekStrip({
  start,
  week,
  sessions,
}: {
  start: string;
  week: number;
  sessions: { date?: string; template_id?: string }[];
}) {
  const coach = useAthleteCoach();
  const dates = weekDates(weekSunday(start, week));
  if (dates.length === 0) return null;
  const races = coach?.races || [];
  return (
    <ol className="rio-week-strip rio-plan-strip" aria-label="Week days">
      {dates.map((date) => {
        const session = sessions.find((item) => item.date === date);
        const race = races.find((item) => item.date === date) || null;
        const chip = raceChipLabel({ templateId: session?.template_id, race });
        return (
          <li key={date} className={chip ? "rio-week-chip is-race" : "rio-week-chip"}>
            <strong>{shortWeekday(date)}</strong>
            <span className={chip ? "rio-race-chip" : undefined} data-testid={chip ? "race-chip" : undefined}>
              {stripText(session?.template_id, chip)}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

export function CoachNotice() {
  const coach = useAthleteCoach();
  if (!coach?.problem && !coach?.note) return null;
  return (
    <>
      {coach.problem ? <ErrorText>{coach.problem}</ErrorText> : null}
      {coach.note ? <p className="rio-settings-note">{coach.note}</p> : null}
    </>
  );
}

export function MainRaceProposal({ onReload }: { onReload: () => void }) {
  const coach = useAthleteCoach();
  if (!coach) return null;
  const pending = coach.proposals.filter((item) => item.kind === "main_race" && item.status === "pending" && item.id);
  if (pending.length === 0) return null;
  return (
    <section className="rio-coach-proposal" aria-label="Main race proposal">
      {pending.map((item) => (
        <div key={item.id}>
          <p>{item.summary}</p>
          <button
            type="button"
            className="rio-primary"
            disabled={coach.busy || previewing()}
            onClick={() => {
              void coach.accept(item.id).then((ok) => {
                if (ok) onReload();
              });
            }}
          >
            Accept
          </button>
          <button
            type="button"
            className="rio-secondary"
            disabled={coach.busy || previewing()}
            onClick={() => {
              void coach.keep(item.id).then((ok) => {
                if (ok) onReload();
              });
            }}
          >
            Keep
          </button>
          <p className="rio-settings-note">Keep leaves this plan&apos;s goal race.</p>
        </div>
      ))}
    </section>
  );
}

export function CoachFrom({ dates }: { dates: readonly string[] | null }) {
  const coach = useAthleteCoach();
  const [pending, setPending] = useState<Record<string, true>>({});
  const heading = fromCoachHeading(coach?.coach || "");
  if (!coach || !heading) return null;
  const rows = coach.exercises.filter((item) => dates == null || dates.includes(item.placedOn));
  if (rows.length === 0) return null;
  return (
    <section className="rio-coach-from" aria-label={heading}>
      <h2 className="rio-section">{heading}</h2>
      <ul className="rio-team-list">
        {rows.map((item) => {
          const logged = item.logged || coach.logged[item.id] === true || pending[item.id] === true;
          const status = exerciseStatus(coach.today, item.placedOn, logged);
          const words = exerciseWords(item.exerciseId);
          return (
            <li key={item.id} data-testid="coach-exercise">
              <label className="rio-check">
                <input
                  type="checkbox"
                  checked={logged}
                  disabled={status !== "open" || previewing()}
                  onChange={(event) => {
                    if (!event.target.checked || pending[item.id]) return;
                    setPending((current) => ({ ...current, [item.id]: true }));
                    void coach.complete(item.id).then((ok) => {
                      if (ok) return;
                      setPending((current) => {
                        const next = { ...current };
                        delete next[item.id];
                        return next;
                      });
                    });
                  }}
                />
                {words}
              </label>
              {status === "not_done" ? <p className="rio-coach-label">Not done</p> : null}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

export function ShareFooter() {
  const coach = useAthleteCoach();
  const line = shareFooter(coach?.coach || "", coach?.share);
  if (!line) return null;
  return (
    <p className="rio-coach-share" data-testid="coach-share">
      {line}
    </p>
  );
}
