# Frontend — Agentic Market Explainer

Next.js (App Router) + Tailwind v4 + shadcn/ui. Talks to the FastAPI backend over the
versioned `/v1` REST + SSE API only — never imports backend code.

```bash
npm install
npm run dev     # http://localhost:3000
```

Set `NEXT_PUBLIC_API_URL` to point at the backend (defaults to `http://localhost:8080`).

- `lib/api.ts` mirrors `backend/volatility_explainer/api/schemas.py` — that file is the
  contract; keep these types in sync with it.
- `app/globals.css` holds the design tokens. Light = white + blue; dark = trading terminal.
  Both themes come from the same variables.
- `components/analytics.tsx` loads the GA4 tag (`gtag.js`) via `next/script` from the root
  layout. It renders only in production builds, so `npm run dev` sends nothing. The
  measurement ID is a public value and lives in that file; set `NEXT_PUBLIC_GA_ID` to
  override it. Client-side route changes are counted by GA4 Enhanced Measurement
  ("page changes based on browser history events") — keep that setting on in the GA admin
  panel, since the SPA fires no extra `page_view` calls.
- `lib/use-typewriter.ts` reveals the write-up at a steady pace, since the server sends it in
  uneven bursts (and a cached answer all at once). `components/md.tsx` renders `**bold**` and
  turns `[n]` markers into links — only from the server's `citations` list, never from the
  model's text, and only for http(s) URLs.
- The frontend and backend deploy separately, and this one usually goes live first, so tolerate
  fields the previous backend doesn't send yet (see the `citations` default in
  `components/investigation-provider.tsx`).
- SEO and link previews come from the `metadata` exports in `app/layout.tsx` and each page,
  built from the constants in `lib/site.ts` (site URL, name, description, preview image):
  - **Canonical URL.** Every page points to `https://market-explainer.com`. The same build is
    also served at `market-explainer.pages.dev`, which `public/_headers` marks `noindex`
    (`headers` in `next.config.ts` don't apply to a static export).
  - **Preview image.** `public/og-image.png` is a plain 1200×630 file; replace it to change the
    preview. A page that sets its own `openGraph` replaces the layout's object, image included,
    so list `OG_IMAGE` again there (see `app/about/page.tsx`).
  - **Sitemap and robots.** `app/sitemap.ts` and `app/robots.ts` build to static `sitemap.xml`
    and `robots.txt`. Under `output: "export"` they need `dynamic = "force-static"`. A new page
    goes in `app/sitemap.ts` too.
  - **Search Console.** The sitemap is submitted in Google Search Console, which tracks
    indexing. Test a changed preview with LinkedIn's Post Inspector, which also refreshes its
    cached copy.
