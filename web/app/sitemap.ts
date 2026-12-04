import type { MetadataRoute } from "next";
import { sitemapEntries } from "@/lib/public-meta";

export default function sitemap(): MetadataRoute.Sitemap {
  return sitemapEntries();
}
