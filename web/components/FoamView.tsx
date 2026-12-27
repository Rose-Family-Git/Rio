"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { Disclosure } from "./Disclosure";
import { FoamLibrary, FoamToday } from "./FoamDay";
import { Footer } from "./Footer";
import { LoadingScreen } from "./LoadingScreen";
import { Nav } from "./Nav";
import { useAuth } from "@/lib/auth";

export function FoamView() {
  const { status, refresh } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (status === "out") router.replace("/sign-in");
  }, [status, router]);

  if (status === "unreachable") {
    return <LoadingScreen label="Starting the server" onRetry={() => void refresh()} />;
  }
  // The roll text is the same for every runner, so it paints while the session
  // probe is still open. A signed-out visit still leaves for sign-in, and this
  // branch paints nothing of the previous runner.
  if (status === "out") return null;
  return <FoamBody />;
}

function FoamBody() {
  const { athlete, status } = useAuth();
  const compact = status === "in" && athlete?.prefs.compact === true;
  return (
    <div className={compact ? "page-foam rio-v3 is-compact" : "page-foam rio-v3"}>
      <Nav active="Foam rolling" />
      <main>
        <header className="rio-hero">
          <h1>Foam rolling</h1>
          <p className="rio-range">A short roll after a hard day or a long run.</p>
        </header>
        {status === "in" && athlete?.today ? <FoamToday date={athlete.today} /> : null}
        <Disclosure title="Details">
          <section className="rio-foam-intro">
            <p>
              After a hard workout or a long run, roll each area for a minute. On an easy day, a rest day, or a race day it
              stays optional, at 30 seconds an area. The order rotates so the same place is not always first. Skip a spot
              that feels sharp.
            </p>
          </section>
        </Disclosure>
        <Disclosure title="Browse full foam rolling library">
          <FoamLibrary />
        </Disclosure>
        <Footer page="foam" />
      </main>
    </div>
  );
}
