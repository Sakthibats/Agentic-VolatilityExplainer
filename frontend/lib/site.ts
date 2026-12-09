/* Who built this and where the code lives: the footer and the About page link to both. */

/** The canonical origin. Absolute URLs in metadata, the sitemap and robots.txt build on it, so
 *  the same build served from market-explainer.pages.dev still points search engines here. */
export const SITE_URL = "https://market-explainer.com";
export const SITE_NAME = "Agentic Market Explainer";
export const SITE_DESCRIPTION =
  "Ask why a stock moved and get a real investigation — live data, ranked hypotheses, traceable sources.";
/** The link preview (LinkedIn, X, Slack). A plain file in public/, so it can be swapped for any
 *  1200x630 PNG. Every page that sets `openGraph` must list it again: a page's openGraph
 *  replaces the layout's wholesale, images included. */
export const OG_IMAGE = {
  url: "/og-image.png",
  width: 1200,
  height: 630,
  alt: `${SITE_NAME}: why did a stock move?`,
};

export const AUTHOR_NAME = "Sakthivel Baskaran";
export const AUTHOR_URL = "https://github.com/Sakthibats";
/** One place to change if the repo is renamed (GitHub redirects the old URL either way). */
export const REPO_URL = "https://github.com/Sakthibats/Agentic-VolatilityExplainer";
/** The one place evaluation, cost and test figures are maintained. */
export const REPORT_URL = `${REPO_URL}/blob/main/docs/EVALUATION.md`;
