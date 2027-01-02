"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Footer } from "./Footer";
import { Nav } from "./Nav";
import { RequireUser } from "./RequireUser";
import { activitySource, introStep } from "@/lib/activity-source";
import { ApiError, api } from "@/lib/api";
import { intervalsProbe } from "@/lib/intervals-client";
import { useAuth } from "@/lib/auth";
import { ErrorText } from "./ErrorText";
import "./vis-11.css";

const STEPS = [
  ["Set your goal", "On Start, enter your 800 m times and choose Generate season plan."],
  ["Check your plan", "Open Plan each day and mark how it went."],
] as const;

export function IntroGuide() {
  return (
    <RequireUser>
      <IntroBody />
    </RequireUser>
  );
}

function IntroBody() {
  const router = useRouter();
  const { athlete, refresh } = useAuth();
  const [error, setError] = useState("");
  const [probed, setProbed] = useState<readonly [string, string] | null>(null);
  const middle = athlete?.intervals_configured === false ? introStep(false) : probed;

  useEffect(() => {
    if (athlete?.intervals_configured === false) return;
    let live = true;
    intervalsProbe()
      .then((probe) => {
        if (live) setProbed(introStep(activitySource(probe).showIntervals));
      })
      .catch(() => {
        if (live) setProbed(introStep(false));
      });
    return () => {
      live = false;
    };
  }, [athlete?.intervals_configured]);

  async function finish() {
    try {
      await api.patchSettings({ intro_seen: true });
      await refresh();
      router.replace("/");
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "The intro guide could not be saved. It will show again next time.",
      );
    }
  }

  return (
    <div className="page-plain rio-vis11">
      <Nav active="Home" />
      <main>
        <section className="rio-intro">
          <p className="rio-intro-kicker">Welcome</p>
          <h1>Start here</h1>
          <ol>
            {[STEPS[0], ...(middle ? [middle] : []), STEPS[1]].map(([title, body], index) => (
              <li key={title}>
                <span>{index + 1}</span>
                <div>
                  <p className="rio-intro-title">{title}</p>
                  <p>{body}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>
        {error ? <ErrorText>{error}</ErrorText> : null}
        <div className="rio-intro-actions">
          <button type="button" className="rio-secondary" onClick={() => void finish()}>
            Skip
          </button>
          <button type="button" className="rio-primary" onClick={() => void finish()}>
            Done
          </button>
        </div>
        <Footer page="intro" />
      </main>
    </div>
  );
}
