import type { MetadataRoute } from "next";

import { SITE_URL } from "@/lib/site";

// Written to out/robots.txt at build time. Cloudflare's managed robots.txt (content signals)
// is prepended to this file at the edge, so both reach crawlers.

// Required by `output: "export"`: the build refuses a metadata route without it.
export const dynamic = "force-static";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: { userAgent: "*", allow: "/" },
    sitemap: `${SITE_URL}/sitemap.xml`,
  };
}
