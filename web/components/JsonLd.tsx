import { serializeJsonLd } from "@/lib/public-meta";

/** Schema.org graph in the document. Crawlers read it without running the app. */
export function JsonLd({ data }: { data: object }) {
  return <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: serializeJsonLd(data) }} />;
}
