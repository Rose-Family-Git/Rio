"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Footer } from "./Footer";
import { Nav } from "./Nav";
import { RequireUser } from "./RequireUser";
import { useAdminOnly } from "./useAdminOnly";
import { ApiError, api, startPreview } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useReviewsEnabled } from "@/lib/reviews-flag";
import { VIS15, adminActionClass } from "@/lib/vis-15";
import { teamsEnabled } from "@/lib/flags";
import { ErrorText } from "./ErrorText";
import { CoachRequestsQueue } from "./CoachRequestsQueue";
import "./vis-15.css";

type Account = { email: string; display_name: string; role: string };
type Photo = { id: string; file: string; credit: string; source: string; enabled: boolean };
type Membership = {
  team_id: string;
  coach_name: string;
  coach_email: string;
  athlete_name: string;
  athlete_email: string;
  status: string;
  share: { plan: boolean; results: boolean; health: boolean };
};

function shareLine(share: Membership["share"] | undefined): string {
  const plan = share?.plan === true;
  const results = share?.results === true;
  const health = share?.health === true;
  return `Plan ${plan ? "on" : "off"}, results ${results ? "on" : "off"}, health ${health ? "on" : "off"}`;
}

export function AdminView() {
  return (
    <RequireUser>
      <AdminBody />
    </RequireUser>
  );
}

function AdminBody() {
  const allowed = useAdminOnly();
  const { athlete } = useAuth();
  const reviewsOn = useReviewsEnabled();
  const router = useRouter();
  const local = athlete?.kind === "local";
  const [accounts, setAccounts] = useState<Account[] | null>(null);
  const [available, setAvailable] = useState(true);
  const [memberships, setMemberships] = useState<Membership[] | null>(null);
  const [membershipAvailable, setMembershipAvailable] = useState(true);
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [heroNote, setHeroNote] = useState("");
  const [heroError, setHeroError] = useState("");
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!allowed) return;
    void (async () => {
      try {
        const [listed, hero, links] = await Promise.all([api.adminAccounts(), api.hero(), api.adminMembership()]);
        setAvailable(listed.available);
        setAccounts(listed.accounts);
        setMembershipAvailable(links.available);
        setMemberships(links.memberships);
        setPhotos(hero.photos);
      } catch (caught) {
        setError(caught instanceof ApiError ? caught.message : "That page is for the admin account.");
      }
    })();
  }, [allowed]);

  async function setRole(email: string, role: "coach" | "athlete") {
    setBusy(true);
    setError("");
    setNote("");
    try {
      const saved = await api.setCoachRole(email, role);
      setAccounts((current) =>
        current ? current.map((row) => (row.email === saved.email ? { ...row, role: saved.role } : row)) : current,
      );
      setNote(saved.role === "coach" ? "Coach role saved." : "Coach role removed.");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "That role could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  async function loadSeason() {
    setBusy(true);
    setError("");
    setNote("");
    try {
      await api.loadTestSeason();
      setNote("TEST Athlete is loaded.");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The test season could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  async function removeSeason() {
    setError("");
    setNote("");
    if (!confirm) {
      setError("Confirm the delete first.");
      return;
    }
    setBusy(true);
    try {
      const body = await api.deleteTestSeason(true);
      setNote(body.message);
      setConfirm(false);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The test season could not be removed.");
    } finally {
      setBusy(false);
    }
  }

  async function openView(path: string) {
    setError("");
    setNote("");
    try {
      const body = await api.testSeason();
      if (!body.loaded) {
        setError("Load the test season first.");
        return;
      }
      startPreview();
      router.push(path);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Load the test season first.");
    }
  }

  function move(index: number, direction: -1 | 1) {
    const next = index + direction;
    if (next < 0 || next >= photos.length) return;
    const copy = photos.slice();
    const [row] = copy.splice(index, 1);
    copy.splice(next, 0, row);
    setPhotos(copy);
  }

  async function savePhotos() {
    setHeroError("");
    setHeroNote("");
    setBusy(true);
    try {
      const saved = await api.saveHero(
        photos.map((photo) => ({ id: photo.id, enabled: photo.enabled, credit: photo.credit })),
      );
      setPhotos(saved.photos);
      setHeroNote("Startup photos saved.");
    } catch (caught) {
      setHeroError(caught instanceof ApiError ? caught.message : "credit is empty");
    } finally {
      setBusy(false);
    }
  }

  if (!allowed) {
    return (
      <div className={`page-admin ${VIS15}`}>
        <Nav />
        <main>
          <p className="rio-wait">Loading</p>
        </main>
      </div>
    );
  }

  return (
    <div className={`page-admin ${VIS15}`}>
      <Nav />
      <main>
        <header className="rio-hero">
          <h1>Admin</h1>
          <p className="rio-range">Accounts and the startup photos.</p>
          {reviewsOn ? (
            <>
              <Link className="rio-secondary rio-queue-link" href="/admin/reviews">
                Review queue
              </Link>
              <Link className="rio-secondary rio-queue-link" href="/admin/reviews/skew">
                Review sources
              </Link>
            </>
          ) : null}
        </header>
        {teamsEnabled() ? <CoachRequestsQueue /> : null}
        <section className="rio-card">
          <p className="rio-mark-label">Accounts</p>
          {!available ? <p className="rio-note">The account list isn&apos;t available on this server yet.</p> : null}
          {available && accounts && accounts.length === 0 ? <p className="rio-empty">No accounts yet.</p> : null}
          {available && accounts && accounts.length > 0 ? (
            <div className="rio-table-wrap">
              <table className="rio-table">
                <thead>
                  <tr>
                    <th>Email</th>
                    <th>Name</th>
                    {local ? null : <th>Role</th>}
                  </tr>
                </thead>
                <tbody>
                  {accounts.map((row) => (
                    <tr key={row.email}>
                      <td>{row.email || "—"}</td>
                      <td>{row.display_name || "—"}</td>
                      {local ? null : (
                        <td>
                          <div>{row.role || "athlete"}</div>
                          {row.role === "coach" ? (
                            <button
                              type="button"
                              className="rio-secondary"
                              disabled={busy}
                              aria-label={`Remove coach role for ${row.email}`}
                              onClick={() => void setRole(row.email, "athlete")}
                            >
                              Remove coach
                            </button>
                          ) : row.role === "athlete" || !row.role ? (
                            <button
                              type="button"
                              className="rio-secondary"
                              disabled={busy}
                              aria-label={`Set coach role for ${row.email}`}
                              onClick={() => void setRole(row.email, "coach")}
                            >
                              Set coach
                            </button>
                          ) : null}
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
          <p className="rio-note">
            {local
              ? "Read only."
              : "The coach role can be set or removed. Nothing else on this list is edited."}
          </p>
        </section>
        <section className="rio-card">
          <p className="rio-mark-label">Membership</p>
          <p className="rio-note">Membership cannot be edited here.</p>
          {!membershipAvailable ? (
            <p className="rio-note">The membership list isn&apos;t available on this server yet.</p>
          ) : null}
          {membershipAvailable && memberships && memberships.length === 0 ? (
            <p className="rio-empty">No team links yet.</p>
          ) : null}
          {membershipAvailable && memberships && memberships.length > 0 ? (
            <div className="rio-table-wrap">
              <table className="rio-table">
                <thead>
                  <tr>
                    <th>Coach</th>
                    <th>Athlete</th>
                    <th>Status</th>
                    <th>Share</th>
                  </tr>
                </thead>
                <tbody>
                  {memberships.map((row) => (
                    <tr key={`${row.team_id}:${row.athlete_email}:${row.status}`}>
                      <td>
                        {row.coach_name || "—"}
                        <div>{row.coach_email || "—"}</div>
                      </td>
                      <td>
                        {row.athlete_name || "—"}
                        <div>{row.athlete_email || "—"}</div>
                      </td>
                      <td>{row.status || "—"}</td>
                      <td>{shareLine(row.share)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </section>
        <section className="rio-card">
          <p className="rio-mark-label">Test season</p>
          <p className="rio-note">A separate TEST athlete with an 800 m season and eight weeks of runs. This login is not changed.</p>
          {error ? <ErrorText>{error}</ErrorText> : null}
          {note ? <p className="rio-note">{note}</p> : null}
          <button type="button" className={adminActionClass("season")} disabled={busy} onClick={() => void loadSeason()}>
            Load test season
          </button>
          <label className="rio-check">
            <input type="checkbox" checked={confirm} onChange={(event) => setConfirm(event.target.checked)} />
            Remove the TEST athlete and all of its data
          </label>
          <button type="button" className="rio-secondary" disabled={busy} onClick={() => void removeSeason()}>
            Delete test season
          </button>
          <div className="rio-admin-views">
            <button type="button" className="rio-secondary" onClick={() => void openView("/home")}>
              View test Home
            </button>
            <button type="button" className="rio-secondary" onClick={() => void openView("/plan")}>
              View test Plan
            </button>
            <button type="button" className="rio-secondary" onClick={() => void openView("/activity")}>
              View test Activity
            </button>
          </div>
        </section>
        <section className="rio-hero-editor">
          <p className="rio-mark-label">Startup photos</p>
          <p className="rio-settings-note">Show, reorder, or edit the credit line.</p>
          {heroNote ? <p className="rio-settings-note">{heroNote}</p> : null}
          {heroError ? <ErrorText>{heroError}</ErrorText> : null}
          {photos.map((photo, index) => (
            <div className="rio-hero-frame" key={photo.id}>
              <p className="rio-photo-credit">{photo.credit}</p>
              <label className="rio-check">
                <input
                  type="checkbox"
                  checked={photo.enabled}
                  onChange={(event) => {
                    const enabled = event.target.checked;
                    setPhotos((current) => current.map((item) => (item.id === photo.id ? { ...item, enabled } : item)));
                  }}
                />
                Show on the startup page
              </label>
              <label>
                Credit line
                <input
                  type="text"
                  value={photo.credit}
                  onChange={(event) => {
                    const credit = event.target.value;
                    setPhotos((current) => current.map((item) => (item.id === photo.id ? { ...item, credit } : item)));
                  }}
                />
              </label>
              <div className="rio-done-row">
                <button type="button" className="rio-secondary" disabled={index === 0} onClick={() => move(index, -1)}>
                  Move up
                </button>
                <button type="button" className="rio-secondary" disabled={index + 1 >= photos.length} onClick={() => move(index, 1)}>
                  Move down
                </button>
              </div>
            </div>
          ))}
          <button type="button" className={adminActionClass("photos")} disabled={busy || photos.length === 0} onClick={() => void savePhotos()}>
            Save photos
          </button>
        </section>
        <Footer page="admin" />
      </main>
    </div>
  );
}
