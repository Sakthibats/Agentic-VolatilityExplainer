import type { MetadataRoute } from "next";

import { SITE_URL } from "@/lib/site";

// Written to out/sitemap.xml at build time. Answers are generated in the browser and never
// stored, so these two pages are everything there is to index. Add a route here when adding a page.

// Required by `output: "export"`: the build refuses a metadata route without it.
export const dynamic = "force-static";

export default function sitemap(): MetadataRoute.Sitemap {
  return [
    { url: SITE_URL, changeFrequency: "weekly", priority: 1 },
    { url: `${SITE_URL}/about`, changeFrequency: "monthly", priority: 0.6 },
  ];
}
