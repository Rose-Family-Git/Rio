import Link from "next/link";
import { JsonLd } from "@/components/JsonLd";
import { PublicTopBar } from "@/components/PublicTopBar";
import { SupportLine } from "@/components/SupportLine";
import { TrackPhoto } from "@/components/TrackPhoto";
import { MEDICAL_NOTE } from "@/lib/glossary";
import { publicJsonLd, publicMetadata } from "@/lib/public-meta";
import "./for-coaches.css";
import "@/components/public-track.css";
import "@/components/homepage-hero.css";

export const metadata = publicMetadata("/for-coaches");

export default function Page() {
  return (
    <div className="page-for-coaches rio-public-page">
      <JsonLd data={publicJsonLd("/for-coaches")} />
      <div className="rio-home-photo" aria-hidden="true">
        <TrackPhoto />
      </div>
      <div className="rio-home-scrim" aria-hidden="true" />
      <PublicTopBar variant="public" loginHref="/sign-in" />
      <main>
        <p className="rio-coach-eyebrow">FOR COACHES</p>
        <h1>Rio for coaches</h1>
        <p className="rio-coach-lede">Coach View lets a coach follow their athletes&apos; 800 m training in one place.</p>
        <div className="rio-coach-grid">
          <section className="rio-glass">
            <p className="rio-coach-num">01</p>
            <h2>What a coach can see</h2>
            <p>
              Each linked athlete&apos;s plan sessions, the results they typed and whether that day was on track, not hitting, or smashing, and the
              exercises, races, events, and workouts the coach placed.
            </p>
          </section>
          <section className="rio-glass">
            <p className="rio-coach-num">02</p>
            <h2>What stays private unless the athlete shares it</h2>
            <p>Heart rate, injury areas, and sore spots. These shares start off.</p>
          </section>
          <section className="rio-glass">
            <p className="rio-coach-num">03</p>
            <h2>What a coach can place</h2>
            <p>
              Prescribed exercises, races or events, and workouts already on the menu. A change to the main race stays a
              proposal until the athlete accepts it.
            </p>
          </section>
          <section className="rio-glass">
            <p className="rio-coach-num">04</p>
            <h2>How access works today</h2>
            <p>
              Coach access is by request. Create a Rio account, then request coach access. An admin reviews each request,
              and the account stays an athlete account until it is approved.
            </p>
            <p>
              Team links are for coaches and athletes who are both 18 or older. A team link is made only when both confirm
              they are 18 or older.
            </p>
          </section>
        </div>
        <div className="rio-coach-band">
          <p className="rio-coach-cta">
            <Link className="rio-coach-primary" href="/create-account">
              Create account
            </Link>
            <Link className="rio-coach-secondary" href="/sign-in">
              Log in
            </Link>
          </p>
          <p>After you sign in, request coach access from the app.</p>
          <p className="rio-medical-note">{MEDICAL_NOTE}</p>
          <p className="rio-coach-band-links">
            <Link href="/tools/800">800m Splits</Link>
            {" · "}
            <Link href="/privacy">Privacy</Link>
            {" · "}
            <Link href="/terms">Terms</Link>
          </p>
        </div>
        <div className="rio-public-support">
          <SupportLine />
        </div>
      </main>
    </div>
  );
}
