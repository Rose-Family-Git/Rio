"use client";

import { Disclosure } from "./Disclosure";
import { Footer } from "./Footer";
import { CoreDay, CoreLibrary } from "./CoreDay";
import { Nav } from "./Nav";
import { RequireUser } from "./RequireUser";
import { useAuth } from "@/lib/auth";

export function CoreView() {
  return (
    <RequireUser title="Core" pageClass="page-core">
      <CoreBody />
    </RequireUser>
  );
}

function CoreBody() {
  const { athlete } = useAuth();
  const compact = athlete?.prefs.compact === true;
  const today = athlete?.today || "";
  return (
    <div className={compact ? "page-core rio-v3 is-compact" : "page-core rio-v3"}>
      <Nav active="Core" />
      <main>
        <header className="rio-hero">
          <h1>Core</h1>
          <p className="rio-range">Today’s circuit is on the workout. A hard day stays near 8 minutes.</p>
        </header>
        {today ? <CoreDay date={today} hideDisclaimer hideLibraryLink checks heading="Today's circuit" /> : null}
        <Disclosure title="Details">
          <section className="rio-core-intro">
            <p>
              An easy day takes 12 to 15. The week rotates anti-extension, anti-rotation, lateral work, flexion, and
              running-specific moves.
            </p>
          </section>
        </Disclosure>
        <Disclosure title="Browse full core library">
          <CoreLibrary />
        </Disclosure>
        <Footer page="core" />
      </main>
    </div>
  );
}
