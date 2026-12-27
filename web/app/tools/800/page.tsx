import Link from "next/link";
import { Footer } from "@/components/Footer";
import { JsonLd } from "@/components/JsonLd";
import { SignedOutNav } from "@/components/SignedOutNav";
import { Tool800Cards } from "@/components/Tool800Cards";
import { publicJsonLd, publicMetadata } from "@/lib/public-meta";
import { SPLIT_REASON, RANGE_REASON, TOOL_ONTOLOGY, tool800Rows, type Tool800Row } from "@/lib/tool-800";
import { Tool800Lookup } from "./Tool800Lookup";
import "./tools.css";
import "@/components/web-01.css";

export const metadata = publicMetadata("/tools/800");

const ROWS = tool800Rows();

function indexRows(rows: readonly Tool800Row[]): Tool800Row[] {
  return rows.filter((row) => row.seconds % 10 === 0);
}

export default function Page() {
  return (
    <div className="page-tool-800">
      <JsonLd data={publicJsonLd("/tools/800")} />
      <SignedOutNav tone="paper" />
      <main>
        <h1>800 splits</h1>
        <p className="rio-tool-lede">
          A free table. It works signed out. Nothing on this page is sent to the server. Each whole second from 1:30.0
          through 4:10.0 is the race splits for that 800: 200, 400, 600, and the finish. The 400 and the 600 are also a
          rough range, one second either side of the split. That range is not a separate 400 or 600 race.
        </p>
        <Tool800Lookup />
        <p>
          <Link className="rio-primary rio-web01-plan" href="/create-account">
            Build a full 800m plan
          </Link>
        </p>
        <nav className="rio-tool-index" aria-label="800 times">
          {indexRows(ROWS).map((row) => (
            <a key={row.seconds} href={`#t800-${row.seconds}`}>
              {row.clock}
            </a>
          ))}
        </nav>
        <div className="rio-tool-scroll">
          <table
            className="rio-tool-table"
            data-reason={`${SPLIT_REASON} ${RANGE_REASON}`}
            data-ontology={TOOL_ONTOLOGY}
          >
            <caption>Race splits for an 800, with the 400 and 600 as a rough range.</caption>
            <thead>
              <tr>
                <th scope="col">800</th>
                <th scope="col">200</th>
                <th scope="col">400</th>
                <th scope="col">600</th>
                <th scope="col">Finish</th>
                <th scope="col">400 rough range</th>
                <th scope="col">600 rough range</th>
                <th scope="col">Call</th>
              </tr>
            </thead>
            <tbody>
              {ROWS.map((row) => (
                <tr key={row.seconds} id={`t800-${row.seconds}`}>
                  <th scope="row">{row.clock}</th>
                  <td>{row.splits[0]}</td>
                  <td>{row.splits[1]}</td>
                  <td>{row.splits[2]}</td>
                  <td>{row.splits[3]}</td>
                  <td>{row.rough400}</td>
                  <td>{row.rough600}</td>
                  <td>{row.call}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <Tool800Cards rows={ROWS} />
        <Footer />
      </main>
    </div>
  );
}
