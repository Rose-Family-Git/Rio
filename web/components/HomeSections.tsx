import Link from "next/link";
import { Preview800 } from "./Preview800";

const HIGHLIGHTS = [
  {
    title: "Personalized season plan",
    body: "A season built from your current 800, goal, and race date, in phases.",
  },
  {
    title: "Workout logging and watch sync",
    body: "Type your runs, upload a .fit, .tcx, or .gpx file, or bring in runs from watches that send them to Intervals.icu (when that connection is on).",
  },
  {
    title: "Race-day splits",
    body: "200m, 400m, and 600m splits for your goal 800.",
  },
  {
    title: "Recovery and stretching",
    body: "Stretching, core, foam rolling, and recovery around your training.",
  },
] as const;

const FAQ = [
  {
    q: "Do I need a watch?",
    a: "No. You can type your runs or upload a file. Watches that send runs to Intervals.icu can bring those runs into Rio when that connection is on.",
  },
  {
    q: "Is Rio for high school and college runners?",
    a: "Yes. Rio is for 800 m runners at any level, and for coaches.",
  },
  {
    q: "Does Rio cost anything?",
    a: "Rio is free while it is in beta.",
  },
  {
    q: "Can coaches use Rio?",
    a: "Yes. Coach access is by request, and team links are for coaches and athletes who are both 18 or older.",
    href: "/for-coaches",
    link: "Rio for coaches",
  },
  {
    q: "How old do I have to be?",
    a: "Rio is for people 13 and older.",
  },
  {
    q: "What happens to my child's data?",
    a: "No ads, no selling or sharing, and the account can be deleted in Settings.",
    href: "/privacy",
    link: "Privacy",
  },
  {
    q: "Is this medical advice?",
    a: "No.",
  },
] as const;

export function HomeSections() {
  return (
    <>
      <Preview800 />
      <section className="rio-home-section" aria-labelledby="built-heading" data-home-section="built">
        <h2 id="built-heading">Built for the 800</h2>
        <p>
          The 800 is its own race. Rio plans it in phases, with track sessions and race splits built from your own times,
          not a stretched distance plan.
        </p>
        <div className="rio-home-cards">
          {HIGHLIGHTS.map((card) => (
            <article key={card.title} className="rio-home-card">
              <h3>{card.title}</h3>
              <p>{card.body}</p>
            </article>
          ))}
        </div>
        <p>
          <Link href="/tools/800">800m Splits</Link>
        </p>
      </section>
      <section className="rio-home-section rio-home-trust" aria-labelledby="trust-heading" data-home-section="trust">
        <h2 id="trust-heading">Trust</h2>
        <ul>
          <li>No ads. Rio does not sell or share your data.</li>
          <li>Delete your account and data anytime in Settings.</li>
          <li>Rio is for people 13 and older.</li>
          <li>Rio gives training guidance. It is not medical advice.</li>
        </ul>
        <p>
          Rio is built by Chase Rose, an 800 m runner. He built it to plan an 800 m season from a runner&apos;s own times
          and the runs they log.
        </p>
      </section>
      <section className="rio-home-section" aria-labelledby="faq-heading" data-home-section="faq">
        <h2 id="faq-heading">Questions</h2>
        <div className="rio-home-faq">
          {FAQ.map((item) => (
            <details key={item.q}>
              <summary>{item.q}</summary>
              <p>
                {item.a}
                {"href" in item ? (
                  <>
                    {" "}
                    <Link href={item.href}>{item.link}</Link>
                  </>
                ) : null}
              </p>
            </details>
          ))}
        </div>
        <div className="rio-home-bottom-cta">
          <Link className="rio-primary rio-home-get" href="/create-account">
            Get started
          </Link>
          <p>Free while in beta.</p>
          <Link className="rio-home-coach" href="/for-coaches">
            Coaching a team?
          </Link>
        </div>
      </section>
    </>
  );
}
