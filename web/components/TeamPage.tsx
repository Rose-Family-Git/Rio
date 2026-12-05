"use client";

import { Footer } from "./Footer";
import { Nav } from "./Nav";
import { RequireUser } from "./RequireUser";
import { YourTeam } from "./YourTeam";

export function TeamPage({ teams = false }: { teams?: boolean }) {
  return (
    <RequireUser title="Your team" pageClass="page-settings">
      <div className="page-settings rio-v3">
        <Nav active="More" />
        <main>
          <header className="rio-hero">
            <h1>Your team</h1>
          </header>
          <YourTeam framed={false} teams={teams} />
          <Footer />
        </main>
      </div>
    </RequireUser>
  );
}
