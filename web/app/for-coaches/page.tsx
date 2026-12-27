import Link from "next/link";
import { Footer } from "@/components/Footer";
import { JsonLd } from "@/components/JsonLd";
import { SignedOutNav } from "@/components/SignedOutNav";
import { publicJsonLd, publicMetadata } from "@/lib/public-meta";
import "./for-coaches.css";

export const metadata = publicMetadata("/for-coaches");

export default function Page() {
  return (
    <div className="page-for-coaches">
      <JsonLd data={publicJsonLd("/for-coaches")} />
      <SignedOutNav tone="paper" />
      <main>
        <h1>Rio for coaches</h1>
        <p className="rio-coach-lede">Coach View lets a coach follow their athletes&apos; 800 m training in one place.</p>
        <section>
          <h2>What a coach can see</h2>
          <p>
            Each linked athlete&apos;s plan sessions, the results they typed and the rules mark on that day, and the
            exercises, races, events, and workouts the coach placed.
          </p>
        </section>
        <section>
          <h2>What stays private unless the athlete shares it</h2>
          <p>Heart rate, injury areas, and sore spots. These shares start off.</p>
        </section>
        <section>
          <h2>What a coach can place</h2>
          <p>
            Prescribed exercises, races or events, and workouts already on the menu. A change to the main race stays a
            proposal until the athlete accepts it.
          </p>
        </section>
        <section>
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
        <p className="rio-coach-cta">
          <Link className="rio-primary rio-coach-primary" href="/create-account">
            Create an account
          </Link>
          <Link className="rio-secondary rio-coach-secondary" href="/sign-in">
            Log in
          </Link>
        </p>
        <p>After you sign in, request coach access from the app.</p>
        <Footer />
      </main>
    </div>
  );
}
