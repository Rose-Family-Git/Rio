import type { Metadata } from "next";
import Link from "next/link";
import { VIS15 } from "@/lib/vis-15";
import "@/components/vis-15.css";

export const metadata: Metadata = { title: "Page not found · RIO" };

export default function NotFound() {
  return (
    <div className={`page-missing ${VIS15}`}>
      <main>
        <p className="rio-missing-mark">RIO</p>
        <h1>Page not found</h1>
        <p>That address is not a page in RIO.</p>
        <Link className="rio-primary rio-missing-home" href="/">
          Back home
        </Link>
      </main>
    </div>
  );
}
