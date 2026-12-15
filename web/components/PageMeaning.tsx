"use client";

import Link from "next/link";
import { Disclosure } from "./Disclosure";
import { sourceSentence } from "@/lib/activity-source";
import { GUIDE_LINK, PAGE_MEANINGS, meaningHref, type PageMeaningId } from "@/lib/guide-copy";
import { useActivitySource } from "@/lib/use-activity-source";

/** The same note, opened from the footer instead of a box at the bottom of the page. */
export function PageMeaning({ page }: { page: PageMeaningId }) {
  const meaning = PAGE_MEANINGS[page];
  const mentionsSource = meaning.sentences.some((sentence) => sentence.includes("Strava"));
  const { showIntervals } = useActivitySource(mentionsSource);
  return (
    <Disclosure className="rio-page-meaning rio-meaning" title="What this page means">
      {meaning.sentences.map((sentence) => (
        <p key={sentence}>{sourceSentence(sentence, showIntervals)}</p>
      ))}
      <p>
        <Link href={meaningHref(meaning.section)}>{GUIDE_LINK}</Link>
      </p>
    </Disclosure>
  );
}
