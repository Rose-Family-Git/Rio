import Link from "next/link";
import { SAMPLE_WEEK } from "@/lib/sample-week";
import { Preview800 } from "./Preview800";

const PROPS = [
  {
    title: "Personalized season plan",
    body: "A season built from your current 800, goal, and race date, in phases.",
  },
  {
    title: "Workout logging and watch sync",
    body: "Type your runs, upload a .fit, .tcx, or .gpx file, or bring in runs from watches that send them to Intervals.icu (when that connection is on).",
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

const TRUST = [
  "No ads. Rio does not sell or share your data.",
  "Delete your account and data anytime in Settings.",
  "Rio is for people 13 and older.",
  "Rio gives training guidance. It is not medical advice.",
] as const;

function splitWeekLine(line: string): { day: string; session: string } {
  const at = line.indexOf(": ");
  if (at < 0) return { day: line, session: "" };
  return { day: line.slice(0, at), session: line.slice(at + 2) };
}

export function HomeSections() {
  return (
    <div className="rio-landing">
      <section
        id="start-the-season"
        className="rio-home-section rio-idea2"
        aria-labelledby="built-heading"
        data-home-section="built"
      >
        <div className="rio-idea2-intro" data-reveal="idea">
          <h2 id="built-heading">Built for the 800</h2>
          <p>
            The 800 is its own race. Rio plans it in phases, with track sessions and race splits built from your own
            times, not a stretched distance plan.
          </p>
        </div>
        <div className="rio-idea2-split">
          <div className="rio-idea2-splits" data-reveal="splits">
            <p className="rio-idea2-kicker">RACE-DAY SPLITS</p>
            <p>200m, 400m, and 600m splits for your goal 800.</p>
            <ol className="rio-idea2-marks">
              <li data-reveal="mark">200M</li>
              <li data-reveal="mark">400M</li>
              <li data-reveal="mark">600M</li>
              <li data-reveal="mark">FINISH</li>
            </ol>
            <p>
              <Link href="/tools/800">800m Splits</Link>
            </p>
          </div>
          <article className="rio-glass rio-sample-week" data-reveal="week">
            <h3>Sample week 1</h3>
            <ul>
              {SAMPLE_WEEK.map((line) => {
                const row = splitWeekLine(line);
                return (
                  <li key={line} data-reveal="week-row">
                    <span>{row.day}:</span> <span>{row.session}</span>
                  </li>
                );
              })}
            </ul>
            <p>A sample week. Your season is built from your own times.</p>
          </article>
        </div>
        <div className="rio-idea2-props" data-reveal="props">
          {PROPS.map((card) => (
            <article key={card.title}>
              <h3>{card.title}</h3>
              <p>{card.body}</p>
            </article>
          ))}
        </div>
      </section>
      <Preview800 />
      <section
        className="rio-home-section rio-home-trust"
        aria-labelledby="trust-heading"
        data-home-section="trust"
        data-reveal="trust"
      >
        <div className="rio-glass rio-lower-card">
          <h2 id="trust-heading">Trust</h2>
          <ol className="rio-trust-rows">
            {TRUST.map((line, index) => (
              <li key={line}>
                <span className="rio-trust-num">{String(index + 1).padStart(2, "0")}</span>
                <span>{line}</span>
              </li>
            ))}
          </ol>
          <p>
            Rio is built by Chase Rose, an 800 m runner. He built it to plan an 800 m season from a runner&apos;s own
            times and the runs they log.
          </p>
        </div>
      </section>
      <section className="rio-home-section" aria-labelledby="faq-heading" data-home-section="faq" data-reveal="faq">
        <div className="rio-glass rio-lower-card">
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
        </div>
      </section>
    </div>
  );
}
