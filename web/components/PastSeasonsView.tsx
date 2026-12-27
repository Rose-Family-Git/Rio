"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Fragment, useEffect, useState, type CSSProperties } from "react";
import { shareHero } from "./present/motion";
import { Footer } from "./Footer";
import { Disclosure } from "./Disclosure";
import { RecapLines } from "./RecapLines";
import { Nav } from "./Nav";
import { SkeletonBlocks } from "./PageSkeleton";
import { RequireUser } from "./RequireUser";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { STAGGER_HOLD_MS, staggerPlays } from "@/lib/motion";
import { VIS15 } from "@/lib/vis-15";
import { oneTimeFormat, planQuery, rowLabel, rowValues, seasonKey, seasonRows, unreadableMessage } from "@/lib/past";
import type { StoredSeason } from "@/lib/types";
import { ErrorText, LoadError } from "./ErrorText";
import "./vis-15.css";

const DELETE_NOTE = "This permanently deletes this season and the workouts stored with it. It can't be undone.";
const CURRENT_NOTE = "This is the season you're training on now. Deleting it takes you to Start to set up a new one.";

export function PastSeasonsView() {
  return (
    <RequireUser title="Past seasons" pageClass="page-past">
      <PastSeasonsBody />
    </RequireUser>
  );
}

function PastSeasonsBody() {
  const { athlete, status } = useAuth();
  const router = useRouter();
  const [rows, setRows] = useState<StoredSeason[] | null>(null);
  const [problem, setProblem] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [notice, setNotice] = useState("");
  const [pending, setPending] = useState("");
  const [confirmError, setConfirmError] = useState("");
  const [busy, setBusy] = useState(false);
  const [arm, setArm] = useState(false);
  const [rise, setRise] = useState(false);

  const dateFormat = athlete?.prefs.date_format === "iso" ? "iso" : "short";
  const compact = athlete?.prefs.compact === true;

  useEffect(() => {
    const key = "rio-motion-page";
    const first = window.sessionStorage.getItem(key) !== "past-seasons";
    window.sessionStorage.setItem(key, "past-seasons");
    if (first) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setArm(true);
    }
  }, []);

  useEffect(() => {
    if (!arm || rows === null) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setRise(true);
    const timer = window.setTimeout(() => setRise(false), STAGGER_HOLD_MS);
    return () => window.clearTimeout(timer);
  }, [arm, rows]);

  useEffect(() => {
    let live = true;
    api
      .pastSeasons()
      .then((body) => {
        if (!live) return;
        setRows(seasonRows(body.seasons, body.open));
        setProblem("");
      })
      .catch((caught) => {
        if (!live) return;
        const message = caught instanceof ApiError ? caught.message : "This account's seasons could not be read.";
        setRows(null);
        setProblem(unreadableMessage(message) || message);
      });
    return () => {
      live = false;
    };
  }, [attempt]);

  async function remove(row: StoredSeason) {
    setBusy(true);
    setConfirmError("");
    try {
      await api.deletePastSeason({ ...row.inputs, confirm: true });
      if (row.current) {
        router.push("/start?new=1");
        return;
      }
      setRows((current) => (current || []).filter((item) => seasonKey(item.inputs) !== seasonKey(row.inputs)));
      setPending("");
      setNotice("Season deleted.");
    } catch (caught) {
      setConfirmError(caught instanceof ApiError ? caught.message : "That season could not be deleted.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={compact ? `page-past rio-v3 ${VIS15} is-compact` : `page-past rio-v3 ${VIS15}`}>
      <Nav active="More" pending={status !== "in"} />
      <main className={rise ? "rio-stagger" : undefined}>
        <header className="rio-hero">
          <h1>Past seasons</h1>
        </header>
        {notice ? <p className="rio-past-deleted">{notice}</p> : null}
        {problem ? <LoadError message={problem} onRetry={() => setAttempt((value) => value + 1)} /> : null}
        {rows === null && !problem ? <SkeletonBlocks /> : null}
        {rows && rows.length === 0 ? <p className="rio-empty">No seasons on this account.</p> : null}
        {rows && rows.length > 0 ? (
          <div className="rio-past-list">
            {[...rows.filter((row) => row.current), ...rows.filter((row) => !row.current)].map((row, index, ordered) => {
              const key = seasonKey(row.inputs);
              const shown = rowValues(row.inputs, dateFormat);
              const open = pending === key;
              const label = rowLabel(row.inputs, dateFormat);
              const earlier = index > 0 && !row.current && ordered[index - 1]?.current;
              return (
                <Fragment key={key}>
                {earlier ? <p className="rio-eyebrow is-quiet rio-past-earlier">Earlier</p> : null}
                <section className={row.current ? "rio-past-item rio-past-feature" : "rio-past-item"}>
                  <div
                    className={staggerPlays(index) ? "rio-past-row is-in-stagger" : "rio-past-row"}
                    style={staggerPlays(index) ? ({ "--stagger-i": String(index) } as CSSProperties) : undefined}
                  >
                    {row.current ? <span className="rio-past-badge">Current season</span> : null}
                    <span className="rio-past-cell">
                      <span className="rio-past-k">Start date</span>
                      <span className="rio-past-v">{shown.start}</span>
                    </span>
                    <span className="rio-past-cell">
                      <span className="rio-past-k">Goal date</span>
                      <span className="rio-past-v">{shown.goal}</span>
                    </span>
                    <span className="rio-past-cell rio-past-time">
                      <span className="rio-past-k">Goal time</span>
                      <span className="rio-past-v">{shown.time}</span>
                    </span>
                  </div>
                  {row.current ? (
                    <Disclosure className="rio-past-recap" title="Season recap">
                      <RecapLines part="season" />
                    </Disclosure>
                  ) : null}
                  <Link className="rio-past-open" href={planQuery(row.inputs)} aria-label={`Open plan, ${label}`} onPointerDown={shareHero}>
                    Open plan
                  </Link>
                  <button
                    type="button"
                    className="rio-past-delete"
                    onClick={() => {
                      setPending(key);
                      setConfirmError("");
                      setNotice("");
                    }}
                  >
                    Delete season
                  </button>
                  {open ? (
                    <div className="rio-past-confirm">
                      <p className="rio-past-confirm-title">Delete this season?</p>
                      {row.current ? <p className="rio-past-current-note">{CURRENT_NOTE}</p> : null}
                      {row.stats.map((stat) => (
                        <div className="rio-past-stat" key={stat.label}>
                          <div className="rio-past-k">{stat.label}</div>
                          <div className="rio-past-v">{stat.label === "Goal time" ? oneTimeFormat(stat.value) : stat.value}</div>
                        </div>
                      ))}
                      <p className="rio-past-confirm-note">{DELETE_NOTE}</p>
                      {confirmError ? <ErrorText>{confirmError}</ErrorText> : null}
                      <div className="rio-done-row rio-past-actions">
                        <button type="button" className="rio-primary" disabled={busy} onClick={() => void remove(row)}>
                          Delete permanently
                        </button>
                        <button
                          type="button"
                          className="rio-secondary"
                          disabled={busy}
                          onClick={() => {
                            setPending("");
                            setConfirmError("");
                          }}
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : null}
                </section>
                </Fragment>
              );
            })}
          </div>
        ) : null}
        <Footer page="past-seasons" />
      </main>
    </div>
  );
}
