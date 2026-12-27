# Privacy

What this app collects, and what it doesn't — kept short and specific rather than legal
boilerplate. Last updated 2026-12-27.

## What's logged

If the app operator has configured Supabase (`SUPABASE_URL`/`SUPABASE_KEY` in `.env`),
each investigation you run is logged for usage analytics:

- **Anonymous ID** — a random ID created when the page loads and held in the page's memory
  only. Nothing is stored on your device for it: reloading the page or opening a new tab starts
  a new one. There's no login, no account, and no linking of your separate visits. (Before
  December 2026 this ID was kept in your browser's local storage and reused across visits; the
  current version deletes that stored copy.)
- **Ticker** and the **question you typed** (if any).
- **Your country** — a two-letter code such as `SG`, looked up from your IP address on the
  server, in a database kept on the server itself (see [Your IP address](#your-ip-address)). Not
  your city, and not your IP address.
- **Whether the move looked normal or unusual** for that stock (`move_assessment`), which
  optional tools the AI chose to call, the resulting hypotheses, and any news citations
  used.
- **How long the request took** (`elapsed_ms`), and **which AI model answered** (`llm_provider`,
  `llm_model`).
- **Automatic quality checks on the AI's explanation** (`quality_flags`) — short labels such as
  `too_long` describing the generated text, not you. The explanation text itself isn't stored.

If Supabase isn't configured, none of the above is collected — logging is a no-op by
design, not a fallback that silently degrades.

### Server logs

Separately, the backend writes operational logs to Google Cloud Logging, where it runs. For each
investigation they record the ticker, which AI model answered, timings, token counts and cost,
which data sources were used, the automatic quality labels, whether you asked a specific question
(**not the question itself**), your country code, and the website the request came from (the
browser's `Origin`, e.g. `https://market-explainer.com`). They do not include your question text,
your anonymous ID, or your IP address.

The hosting platform (Google Cloud Run) also keeps its own standard request logs, which include
each request's IP address and browser user agent. Those are kept by Google Cloud for its default
retention period (30 days) and used only for operating and debugging the service.

### Your IP address

When you start an investigation, the server looks up which country your IP address belongs to,
keeps the two-letter country code, and discards the address. The lookup uses a copy of
[DB-IP](https://db-ip.com)'s free country database stored on the server, so your address is not
sent to any geolocation service. Apart from Cloud Run's own request logs above, the app never
logs or stores your IP address.

## Website analytics (Google Analytics)

The website uses **Google Analytics 4** to count visits. Google's script runs in your browser and
collects page views, the page that linked you here, your device type, browser and screen size, and
an approximate location (country and city) that Google derives from your IP address. Google
Analytics 4 does not log or store IP addresses. It sets first-party cookies (`_ga` and `_ga_…`)
that recognise your browser on later visits; they last up to two years. This data is processed by
Google under [Google's privacy policy](https://policies.google.com/privacy) and is separate from
the investigation log above: the two are not linked.

To opt out, block cookies for this site, use a content blocker, or install Google's
[opt-out browser add-on](https://tools.google.com/dlpage/gaoptout).

## Stored in your browser

- **Your model choice** (OpenAI or Claude), in local storage, so the picker remembers it.
- **Your theme** (light or dark), in local storage.

Both stay on your device. The model choice is sent with each investigation you start, because it
decides which AI answers.

## What's NOT collected

- No account, email, or login is required to use the app.
- No IP address, device fingerprint, or cross-visit identifier in the app's own logs (the
  hosting platform's request logs and Google Analytics are described above).
- No advertising trackers.

## One caveat

The question you type is logged as free text. If you type something identifying in your
question, that text is stored as-is — the app doesn't scan for or redact personal
information. Avoid including anything sensitive in your query.

## Where it's stored

The investigation log: in the operator's own Supabase (Postgres) project, in a `query_log` table
(see [`backend/volatility_explainer/analytics/supabase_logger.py`](backend/volatility_explainer/analytics/supabase_logger.py)
for the exact fields written). Not shared with any third party beyond Supabase itself as
the hosting provider. Website analytics: with Google, as described above.

IP geolocation by [DB-IP](https://db-ip.com), licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Questions

Reach out via the Feedback link in the app footer, or open an issue on the
[GitHub repo](https://github.com/Sakthibats/Agentic-VolatilityExplainer).
