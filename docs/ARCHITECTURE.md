# Architecture

The deep reference. For the one-screen overview, goals, and the decision log behind all of this,
start with [AGENTS.md](../AGENTS.md).

---

## Repo map

The file-by-file map lives in [AGENTS.md → Repo map](../AGENTS.md#repo-map), so there is one copy
to keep current. AI assistants load it automatically.

---

## Request lifecycle

Read [`api/service.py`](../backend/volatility_explainer/api/service.py) and
[`agent/orchestrator.py`](../backend/volatility_explainer/agent/orchestrator.py) together — that is
the whole flow.

1. **Scope gate** ([`query/parsing.py`](../backend/volatility_explainer/query/parsing.py)). A query
   of more than 4 words with no local financial signal is rejected before touching yfinance or an
   LLM. Ticker resolution runs cheapest first: concept phrases (`gold` → a fund search) →
   uppercase ticker tokens → company-name search (the whole multi-word name first, then single
   words; must be a name *prefix* match, so "bake a cake" can't resolve to CAKE) → a conservative
   LLM fallback. A query of 4 words or fewer that resolved by company name counts as a lookup only
   if its other words are filler or part of that company's name, so "my mom scold me" ("mom" →
   Momentus) is rejected here rather than reaching the model. Every rejection shows the same
   fixed message (`OUT_OF_SCOPE_MESSAGE`).
2. **`investigation_started`** fires as soon as a ticker resolves, so the frontend starts loading the
   chart and stats while the agent works.
3. **Final-answer cache** — only on the no-question path ("explain the recent price action"), which
   is generic by construction. A question-specific ask always runs fresh.
4. **Deterministic prefetch.** `get_price_data` and `get_events` run in parallel before any LLM
   turn, and are spliced into the history as a synthetic `tool_use`/`tool_result` pair, so the
   model reads them exactly like calls it made itself.
5. **`move_assessment` is computed in code** ([`significance.py`](../backend/volatility_explainer/significance.py), pure
   functions that `tools/price.py` feeds with the fetched history),
   on two axes: relative (|change| vs. this stock's expected move — one standard deviation, scaled
   by √time from annualized realized vol — banded typical < 1.5x ≤ elevated < 2.5x ≤ unusual) and
   absolute (a stock-agnostic magnitude floor, so a chronically volatile name can't get an 18% drop
   called "typical"). Output: an `overall` level plus one plain-English flag per non-typical
   horizon (1d/1w/2w/1mo/ytd/1y). The reader-facing overview states the stock's usual daily range
   ("usually moves up to about 3.7% a day") and names the absolute floor only as a comparison
   with other stocks ("normal for DDOG, but large by most stocks' standards").
   All of this is built on regular-session closes. Outside 9:30–16:00 ET, `get_price_data` also
   reads yfinance's `info` for the latest pre- or post-market trade and reports it beside the
   close as `extended_hours` (price and % change from the close). It never feeds the horizon
   changes, realized vol or verdicts, because extended-hours trading is thin. `session_date` /
   `session_is_today` say which session the numbers end on, so before the open, overnight and at
   weekends the overview names that session's weekday instead of calling it "today". The
   sidebar's stats show the same extended-hours trade.
6. **Tool-use loop.** Model from `settings.anthropic_model` (default `claude-haiku-5-5`),
   `tool_choice: {"type": "any"}`, max **7 turns**. Turn 1 is the real tool-selection layer: the
   model picks whichever tools help and calls them together; they fan out with `asyncio.gather`,
   each on a worker thread under a **15 s** timeout. A tool already called this run is served from
   memory, not re-fetched. Most investigations resolve in one round.
7. **Only two ways to finish:** `submit_analysis` (≤4 tiles → 2–3 ranked hypotheses → explanation) or
   `flag_out_of_scope`. The latter takes no input: the server returns the scope gate's fixed
   message, so a refusal costs a few output tokens and reads the same on both vendors. If the model
   writes prose, the loop stops and the run comes back `status: "incomplete"` rather than hanging.
8. **Streaming the write-up, in two paragraphs.** Right after the pre-fetch,
   `significance.describe_move` turns the price data into a factual "what happened" paragraph — no
   LLM — sent as a single `overview` event and quoted to the model so it doesn't repeat it. Every
   turn is streamed; while `submit_analysis` is generated, its `explanation` field (the "why") is
   extracted from the partial JSON and emitted as cumulative `summary` events. `explanation` is the
   schema's LAST property on purpose: the model writes it after committing to tiles and ranked
   hypotheses, so the conclusion follows the reasoning. It is returned as `AnalysisResult.summary`.
9. **Server-side post-processing.**
   - *Citations.* `get_news` headlines with a URL are numbered (`ref` 1..n) before the model sees
     them. The explanation cites evidence as `[n]`; the server resolves each number to that
     headline's real link (`AnalysisResult.citations`) and removes any number that matches
     nothing. The news tile cites the first 3 headlines under the same numbers.
   - *Price anchoring.* Analyst upside is re-anchored to the same price the overview quotes.
   - *Quality checks* ([`agent/quality.py`](../backend/volatility_explainer/agent/quality.py)).
     Cheap heuristics flag known failure modes in the explanation: too long, restating the
     overview's figures, size words stronger than the code's verdict, analyst consensus offered
     as a cause, unmeasured forces (momentum, institutional conviction…), a causal claim with no
     citation, and invalid citation numbers. Flags are printed as a `[quality]` log line, stored in
     the usage log's `quality_flags` column, and saved with each run under `VOLX_SAVE_RUNS` —
     measured, never used to rewrite the text, and not part of the API contract.
10. **Shaping and logging.** `service.py` coerces the model output into schema objects (skipping
    malformed entries) and logs usage in the background (see [Usage log](#usage-log-supabase)). It
    never raises — failures come back as `status: "error"`.

---

## Failure modes and controls

An LLM explaining market moves can fail in a few predictable ways. Each one is handled in code, not
left to the prompt, and each control is pinned by tests.

| Risk | Control | Where |
|---|---|---|
| The model calls a 1% move a "crash", or plays down an 18% drop | Significance is computed **in code** against the stock's own √time-scaled realized vol, plus an absolute floor. The model reads the verdict and can't override it. The user's wording is not treated as evidence | [`significance.py`](../backend/volatility_explainer/significance.py), framing rule in [`agent/prompts.py`](../backend/volatility_explainer/agent/prompts.py) |
| Invented sources or links | Headlines are numbered by the server. The model may only cite `[n]`, and the server turns each number into a real URL or removes it. A link can't come from the model | [`agent/answer.py`](../backend/volatility_explainer/agent/answer.py) |
| Free-form or unparseable output | The only ways to end a run are the `submit_analysis` or `flag_out_of_scope` tool calls, so the answer always has a schema. If the model writes prose instead, the run returns `incomplete`; the prose is never parsed | [`agent/tool_schemas.py`](../backend/volatility_explainer/agent/tool_schemas.py) |
| One company's data served as another's | A run covers one ticker. A tool call for any other is refused with an explanation, never fetched or cached | [`agent/orchestrator.py`](../backend/volatility_explainer/agent/orchestrator.py) |
| A malformed or cut-off answer | Wrong-typed fields are repaired and reported. An answer with no explanation is `incomplete`, so it is never cached | [`agent/answer.py`](../backend/volatility_explainer/agent/answer.py) |
| Runaway loops and spend | At most 7 turns, a 15 s timeout per tool, a small model on each vendor, layered caching and prompt caching | [`agent/orchestrator.py`](../backend/volatility_explainer/agent/orchestrator.py) |
| Off-topic use or advice-seeking | A scope guardrail runs before any LLM call, and the model has its own out-of-scope exit. The product describes past price action only; it never gives signals or recommendations | [`query/parsing.py`](../backend/volatility_explainer/query/parsing.py) |
| A data source fails | Every tool falls back to yfinance. Redis, Supabase, Finnhub and FRED are all optional, and `service.analyze()` never raises | [`tools/`](../backend/volatility_explainer/tools/) |
| An upstream API silently changes shape | Live contract tests run weekly and on PRs that touch data code. A failed scheduled run opens an issue | [`tests/tools/test_live_contracts.py`](../tests/tools/test_live_contracts.py) |
| A weak or misleading write-up | Plain-code checks score every explanation for known failure modes, including overstating the move, analyst consensus offered as a cause, uncited catalysts and invalid citations. The flags are logged per run and never alter the answer. Real bad write-ups are pinned as regression tests | [`agent/quality.py`](../backend/volatility_explainer/agent/quality.py), [`tests/agent/test_quality.py`](../tests/agent/test_quality.py) |
| A loop change breaks agent behaviour | Scripted fake Anthropic and OpenAI streams drive the whole loop in tests: tool choice, timeouts, turn limits, terminal tools, prose endings and citations. An API test checks that a client disconnect doesn't cancel the run | [`tests/agent/test_orchestrator.py`](../tests/agent/test_orchestrator.py), [`tests/api/test_api.py`](../tests/api/test_api.py) |

**Not covered yet:** whether the model named the *true* cause
([why](EVALUATION.md#the-main-limitation-no-causal-ground-truth)), and rate limiting and a
locked-down CORS policy ([Phase 4](ROADMAP.md#phase-4--metering-and-rate-limiting-next-not-started)).

---

## The `/v1` API

| Endpoint | Notes |
|---|---|
| `POST /v1/analyze` | SSE by default; `?stream=false` returns one `AnalysisResult` JSON document. Optional `x-session-id` header (a UUID is minted otherwise). Body: `{"query": "...", "provider": "openai"}`: query 1–500 chars; `provider` (`openai` \| `anthropic`) is optional and defaults to `LLM_PROVIDER`. It picks only the vendor; each vendor's model is server config. A vendor without an API key ends the run at once with an `error` event |
| `GET /v1/models` | `{"options": [ModelOption]}`: each vendor the model picker offers, with the model ID this server runs for it, its reasoning setting, and `available`, and when it's false, `unavailable_reason`: `not_configured` (no API key) or `out_of_credits` (the account ran dry; cleared after 5 minutes). OpenAI first |
| `GET /v1/tickers/{ticker}/history?period=` | `1W` / `1M` / `6M` / `YTD` / `1Y` |
| `GET /v1/tickers/{ticker}/stats` | quick stats + analyst targets for the sidebar |
| `GET /v1/health` | `{"status": "ok", "version": ...}` |

To stream an investigation without the frontend:

```bash
curl -N -X POST localhost:8080/v1/analyze -H 'content-type: application/json' \
     -d '{"query": "why is TSLA down", "provider": "openai"}'
```

SSE events (payload models in [`api/schemas.py`](../backend/volatility_explainer/api/schemas.py)):

```
investigation_started   → InvestigationStarted    once, when the ticker resolves
step        (0..n)      → Step                    progress label, emitted BEFORE the work it names
overview    (0..1)      → Overview                "what happened", computed in code, right after the price fetch
summary     (0..n)      → SummaryProgress         cumulative "why" text from the model — replace, don't append
result | guardrail      → AnalysisResult | Guardrail   exactly one, terminal
error                   → ApiError                terminal, on failure
```

`AnalysisResult` — the `result` payload, and the whole body with `?stream=false` — carries `status`,
`overview` (from code), `summary` (the model's explanation, which may contain `[n]` markers),
`citations` (the sources those markers point to: `number`, `source`, `url`), `tiles` (each with its
own citations), `hypotheses`, `cache_hits` and `error_message`. Clients should treat a missing
field added later (such as `citations`) as empty: the frontend and backend deploy independently.

**Disconnect semantics:** the investigation is an independent `asyncio.Task` feeding a queue. If the
client disconnects, only the SSE generator is cancelled; the run finishes and lands in the caches
(finish-and-cache).

---

## Caching

Five layers, each with its own job. Everything except the process memo and prompt caching is a
no-op without `REDIS_URL`.

1. **Per-tool cache** ([`clients/redis_cache.py`](../backend/volatility_explainer/clients/redis_cache.py)).
   Checked tool by tool right before each fetch — an in-process memo first, then Redis — so a tool
   the investigation never needs is never looked up. A hit still gets a fresh LLM synthesis.
   `get_macro` is market-wide and cached under one shared key.

   | TTL | Tools |
   |---|---|
   | 15 min | `get_price_data`, `get_macro` |
   | 30 min | `get_options_data`, `get_sector_comparison` |
   | 1 hour | `get_options_positioning` |
   | 4 hours | `get_news` |
   | 12 hours | `get_analyst_sentiment` (also expires at midnight) |
   | 24 hours | `get_events` (also expires at midnight) |

   Day-scoped tools expire at midnight because their payloads embed day counts ("earnings in 8
   days") that are only correct on the day they were computed.
2. **Final-answer cache** (15 min) — skips tools *and* the LLM, only on the no-question path. Keyed
   by vendor and ticker (`final_answer:openai:AAPL`), so switching models never serves the
   other model's answer. Written back on a background thread.
3. **Anthropic prompt caching** — the system prompt and tool list carry `cache_control`, so only the
   growing tool-result tail is processed fresh each turn.
4. A 30-second in-process cache inside `options.py` for the expensive chain fetch.
5. **Snapshot memo** ([`marketdata/snapshots.py`](../backend/volatility_explainer/marketdata/snapshots.py)):
   chart history and yfinance's `Ticker.info` (one scrape shared by both sidebar panels) sit in the
   in-process memo for 5 minutes. Every investigation loads both endpoints, and Yahoo throttles by
   IP, so uncached page loads would eat into the agent's own yfinance fallback budget.

Failures are never cached at any layer, and neither is a failed ticker lookup in
`query/parsing.py`, so one upstream blip is retried on the next request instead of sticking for the
life of the process. Redis calls time out after 2 s, so a hung Redis degrades to a cache miss.

---

## Frontend

- **State lives in `InvestigationProvider`, in the root layout**, so switching between Home and About
  doesn't unmount an in-flight investigation or its SSE stream.
- **Model picker** (`components/model-picker.tsx`, at the left of the query bar, where the search
  icon was): the current vendor's logo (`components/vendor-icons.tsx`, monochrome so the theme
  holds) opens a menu listing each vendor with the model ID and reasoning setting from
  `GET /v1/models`. Disabled while a run is in progress. The choice (default OpenAI) is saved in
  `localStorage` by `lib/model-choice.ts`, which falls back to the other vendor, unsaved, if the
  server reports the chosen one unavailable. `investigate()` reads it when a run starts and sends
  it as `provider`. Against a backend without `/v1/models` the picker still works, without model
  names.
- **SSE is parsed by hand from the fetch body** (`lib/api.ts`), because `EventSource` can't POST. A new
  query aborts the previous stream.
- **The write-up is revealed on the client** (`lib/use-typewriter.ts`). The overview arrives as one
  event, the explanation in bursts, a cached answer all at once; a steady reveal that speeds up
  when behind makes all three read as streamed text. The "why" waits for the "what happened"
  paragraph, and reduced-motion users get the text immediately.
- **Citations render only from the server's list** (`components/md.tsx`). A `[n]` in the explanation
  becomes a superscript link only when `result.citations` has that number with an http(s) URL, and a
  sources line follows the paragraph. `InvestigationProvider` defaults a missing `citations` to `[]`,
  so this frontend can go live before the backend that sends it.
- **Theme:** `next-themes` with a class strategy, light by default. All colours are CSS variables in
  `app/globals.css`.
- **Analytics:** GA4 via `components/analytics.tsx`, production builds only.
- **Static export:** `next build` writes `frontend/out/`; there is no Node server in production.
- **Search and link previews:** every page is prerendered HTML with its own title, description,
  canonical URL (`market-explainer.com`) and Open Graph / X card tags, set in the `metadata`
  exports from constants in `lib/site.ts`. The preview image is a plain file,
  `public/og-image.png`. A page that sets `openGraph` replaces the layout's object wholesale, so
  it must list `OG_IMAGE` again. `app/sitemap.ts` and `app/robots.ts` are built to static files
  (`dynamic = "force-static"` is required under `output: "export"`). The same build is also
  served at `market-explainer.pages.dev`; `public/_headers` marks that host `noindex`, because
  `next.config` headers don't apply to a static export. Only Home and About can be indexed:
  answers are generated in the browser and never stored.

---

## Deployment

Pipelines are path-filtered, so a frontend commit never rebuilds the backend image and vice versa.

| Workflow | Trigger | What it does |
|---|---|---|
| [`test.yml`](../.github/workflows/test.yml) | pushes to non-main branches + all PRs | `pytest -q` + `ruff check backend tests evals scripts` (Python 3.11) |
| [`docker-publish.yml`](../.github/workflows/docker-publish.yml) | push to `main` touching `backend/`, `tests/`, `Dockerfile`, `pyproject.toml` | tests → build and push `sakthibas98/agentic-market-explainer:{latest,run#}` → wait until `mirror.gcr.io` serves the tag (Cloud Run pulls Docker Hub through it, and it can lag a push by minutes) → `gcloud run deploy` |
| [`frontend-deploy.yml`](../.github/workflows/frontend-deploy.yml) | `frontend/` changes (PRs build + lint only) | `npm ci` → lint (blocking) → static export → Cloudflare Pages |
| [`live-contracts.yml`](../.github/workflows/live-contracts.yml) | Mondays 06:00 UTC, manual, PRs touching tools/clients | `pytest -m live` with spaced retries; scheduled failures open a `live-contracts` issue |

**Backend** → Google Cloud Run, service `agentic-market-explainer`, project
`agenticmarketexplainer-501814`, region `asia-southeast1`. Multi-stage Dockerfile (dependency layer
keyed only on `pyproject.toml`), non-root `appuser`, `/v1/health` healthcheck, honours Cloud Run's
`$PORT`.

**Cloud Run service settings** are set in the console, not in the repo. The deploy step passes only
`--image`, so they carry over from one deploy to the next. Check them with `gcloud run services
describe agentic-market-explainer --region=asia-southeast1`.

| Setting | Value | Why |
|---|---|---|
| Min instances (service-wide) | **0** | Scale to zero. A warm instance cost about $13.60/month while idle (1 vCPU + 0.5 GiB, Tier 2 list price), which was most of the Cloud Run bill. *Cost:* after about 15 idle minutes, the next request waits a few seconds for a cold start. Changed from 1 on 2026-12-26 |
| Max instances (service-wide) | 3 | Caps spend until Phase 4 adds rate limiting |
| CPU / memory | 1 vCPU / 512 MiB | Below 1 vCPU, Cloud Run forces concurrency down to 1. One page load sends 3–4 requests at once (`/analyze` plus history, stats and models), so 3 instances would serve about one visitor at a time. The app takes about 140 MiB after imports, before any request, and a run adds DataFrames and options chains, so 256 MiB risks the instance being killed mid-run |
| Billing | Request-based | CPU is billed only while a request is in progress |
| Concurrency | 80 | Runs are I/O-bound (LLM and upstream APIs), so one instance can serve many at once |
| Request timeout | 300 s | Well above a full investigation (≤7 turns, 15 s per tool) |
| Startup CPU boost | On | Shortens cold starts, which matters with min instances at 0 |
| Container port | 8501 | Left over from the Streamlit app. Harmless: Cloud Run passes it in `$PORT`, and uvicorn listens on that |

Use `gcloud run services update … --min=N` to change the service-wide minimum. `--min-instances`
sets a per-revision value and deploys a new revision.

**Frontend** → Cloudflare Pages, project `market-explainer`. `NEXT_PUBLIC_API_URL` is inlined at
build time, so the workflow hard-fails if the repo variable is unset rather than shipping a bundle
that points at `localhost:8080`.

Required CI secrets/vars: `DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN`, `GCP_SA_KEY`,
`CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `FINNHUB_API_KEY` (live contracts), and the repo
variable `NEXT_PUBLIC_API_URL`.

---

## Configuration

Settings load through pydantic-settings from `.env` at the repo root, regardless of CWD.

| Var | Required? | Effect if missing |
|---|---|---|
| `ANTHROPIC_API_KEY` | for Claude runs (Claude picked in the UI, or no `provider` with `LLM_PROVIDER=anthropic`) | Those runs end at once with a "Claude isn't set up" error; chart/stats endpoints still work |
| `LLM_PROVIDER` | no | `anthropic` (default) or `openai`: the vendor for requests that don't name one, and always for the ticker-resolution fallback. The web UI always names one (its picker defaults to OpenAI) |
| `ANTHROPIC_MODEL` | no | Defaults to `claude-haiku-5-5` (Haiku 4.5 until 2026-11-10) |
| `OPENAI_API_KEY` | for OpenAI runs, which the web UI defaults to | Those runs end at once with an "OpenAI isn't set up" error. Also used by `python -m evals.run` for OpenAI arms |
| `OPENAI_MODEL` | no | Defaults to `gpt-6-luna` |
| `OPENAI_REASONING_EFFORT` | no | `none` / `low` (default) / `medium` / `high`, for OpenAI reasoning models |
| `FINNHUB_API_KEY` | no | Quotes, news and upcoming earnings fall back to yfinance |
| `FRED_API_KEY` | no | Macro falls back to yfinance `^VIX` / `^GSPC` |
| `REDIS_URL` | no | Redis tool cache and final-answer cache become no-ops (process memo remains) |
| `SUPABASE_URL` / `SUPABASE_KEY` | no | Usage logging becomes a no-op. Service-role key: server-side only |
| `GEOIP_DB_PATH` | no | The visitor-country database (`analytics/geo.py`). The Docker image sets it to the copy downloaded at build time; unset (local runs), no country is recorded |
| `LOG_FORMAT` | no | `json` or `text`. Defaults to JSON on Cloud Run (detected by `K_SERVICE`) and text elsewhere |
| `LOG_LEVEL` | no | Defaults to `INFO`. httpx/httpcore/urllib3 stay at `WARNING` regardless, so request URLs (FRED's carries its key) are never logged |
| `VOLX_LOG_LLM_PAYLOAD=1` | no | Enables per-turn payload sizes, content-block breakdown and full message dumps |
| `VOLX_SAVE_RUNS=runs.jsonl` | no | Appends every finished run (raw and resolved explanation, tool data, quality flags) to that file, for `scripts/quality_report.py`. Local use |
| `NEXT_PUBLIC_API_URL` (frontend) | build time | Defaults to `http://localhost:8080` |
| `NEXT_PUBLIC_GA_ID` (frontend) | no | Falls back to the checked-in GA4 ID |

A `REDIS_URL` shared with a deployed instance shares its cache too, so a local code change may not
show for a ticker until its cached data expires (see [Caching](#caching)).

---

## Usage log (Supabase)

Optional — a no-op without `SUPABASE_URL` / `SUPABASE_KEY`. `analytics/supabase_logger.py` writes one
`query_log` row per investigation through a bounded queue and a single background worker: session
ID, ticker, question, status, `move_assessment`, tools called (live or cached), hypotheses, news-tile
citations, `quality_flags` (`{}` = checked and clean, `NULL` = nothing to check), elapsed time, and
the model that ran it (`llm_provider`, `llm_model`; [`docs/sql/query_log_llm_model.sql`](sql/query_log_llm_model.sql)),
and the visitor's country (`country`; [`docs/sql/query_log_country.sql`](sql/query_log_country.sql)).
The reader-facing version of this list is [PRIVACY.md](../PRIVACY.md).

- **Country, never the IP address.** `api/app.py` takes the right-most public address in
  `X-Forwarded-For` (Cloud Run appends the client's; earlier entries can be forged), looks it up
  in [`analytics/geo.py`](../backend/volatility_explainer/analytics/geo.py) and passes on only
  the code. The lookup is local: DB-IP's free IP-to-Country Lite database (CC BY 4.0, attribution
  in PRIVACY.md), downloaded by the Dockerfile on every backend build. A failed download doesn't
  fail the build; the image then records no country. Put a load balancer in front of Cloud Run
  and `client_ip` must skip its address too.

- **The table's original schema isn't in the repo.** Changes made since are, as SQL in
  [`docs/sql/`](sql/), run by hand in the Supabase SQL editor.
- **Schema first, then code.** Supabase rejects a row carrying a column it doesn't have. The logger
  retries, then appends the row to `data/failed_query_log.jsonl` under the working directory
  (`/app/data` in the image, the volume docker-compose mounts) — which doesn't survive a Cloud Run
  instance restart. So run a new column's SQL *before* deploying code that sends it, and to remove
  one, revert the code first.
- **Cached answers log their flags again.** A final-answer cache hit carries the original run's
  `quality_flags`, so flag counts slightly over-weight popular tickers.

---

## Observability

[`observability.py`](../backend/volatility_explainer/observability.py) configures logging once,
from `api/app.py` (and from the eval CLIs). On Cloud Run each line is one JSON object, which Cloud
Logging turns into a structured entry: `severity` sets the level and every other key is a
searchable `jsonPayload` field. Locally the same lines print as text. `LOG_FORMAT` and `LOG_LEVEL`
override both. Every line logged during an investigation carries its `run_id`, including lines from
tool worker threads, so one run's lines can be pulled out of interleaved traffic. As the last step
before a line is written, every configured secret (each `SecretStr` setting, and the password inside
`REDIS_URL`) is replaced with `[REDACTED]`, in the message and any traceback. This is a safety net:
each client already keeps its key out of URLs and error text.

**The `run` event.** `service._log_run` writes exactly one line per investigation, whatever the
outcome (complete, incomplete, guardrail, error):

| Field | Meaning |
|---|---|
| `status`, `elapsed_ms`, `error` | outcome; `error` is the exception type on failure (the message and traceback are in the line before it) |
| `ticker`, `provider`, `model`, `question` | what ran; `question` is whether a specific question was asked, never its text |
| `final_answer_cached` | served from the final-answer cache; such runs carry no token or cost fields, since that spend was counted when the answer was made |
| `turns`, `input_tokens`, `cache_read_tokens`, `cache_write_tokens`, `output_tokens`, `reasoning_tokens`, `cost_usd`, `llm_ms`, `tool_ms`, `tool_rounds` | from `result["usage"]` (live runs only) |
| `tools`, `tools_cached`, `quality_flags`, `answer_repairs` | what the agent fetched, what came from cache, and the measured write-up quality |
| `origin` | the browser's `Origin` header: which sites call the API, the input for narrowing CORS later |
| `country` | the visitor's two-letter country code (`analytics/geo.py`); `null` when unknown. Never the IP address |

Never logged: the query text, the session ID, or an IP address (see [PRIVACY.md](../PRIVACY.md)).
That includes failure lines: a failed Supabase write logs only the row's ticker and status, and a
failed yfinance ticker search only the error type (its message repeats the search text).

Useful Cloud Logging filters:

```
jsonPayload.event="run"                                    -- every investigation
jsonPayload.event="run" AND jsonPayload.status!="complete" -- anything that didn't finish
jsonPayload.event="run" AND jsonPayload.cost_usd>0.005     -- unusually expensive runs
jsonPayload.run_id="<id>"                                  -- one run, every line
severity>=WARNING                                          -- tool fallbacks and failures
```

**When a vendor runs out of credits.** Credits are prepaid and topped up by hand, so an empty
account is an outage for that vendor, not a bill. Each adapter turns its vendor's error (Anthropic:
402 `billing_error`; OpenAI: 429 `insufficient_quota`) into `llm.base.OutOfCredits`. The service
then:

- tells the reader to switch model ("Claude is unavailable right now: this demo has run out of
  Claude credits. Switch to OpenAI…");
- refuses that vendor up front for 5 minutes (`_CREDITS_COOLDOWN_SECONDS`, per instance), so later
  runs fail at once without fetching data, and `GET /v1/models` reports it `available: false` with
  `unavailable_reason: "out_of_credits"`, which steers the picker to the other vendor;
- logs one ERROR line with `jsonPayload.alert="llm_out_of_credits"` and the vendor.

One-time setup, so that line reaches you by email: in the Cloud Console open **Logging → Logs
Explorer**, run

```
resource.type="cloud_run_revision" AND jsonPayload.alert="llm_out_of_credits"
```

then **Actions → Create log alert**: name it "LLM out of credits", set the time between
notifications (1 hour is plenty), and pick or create an email notification channel.

The older text lines are kept as messages (`[agent]` per-tool timings and cache hits, `[llm]` per-turn
usage and latency, `[redis]` final-answer lookups, `[quality] TICKER flags…`, `[answer] … repaired`),
so existing searches still match. Quality flags are also stored per run in the Supabase usage log's
`quality_flags` column; the migration and reporting queries are in
[`docs/sql/query_log_quality_flags.sql`](sql/query_log_quality_flags.sql).

---

## Testing strategy

- **Offline by default.** `pyproject.toml` sets `-m 'not live'`, so `pytest -q` never touches the
  network. Data sources are mocked at module level.
- **The loop is pinned with a fake Anthropic client** that replays scripted responses as real
  streaming events (including chunked `input_json_delta`s), so the partial-JSON explanation extraction
  runs for real.
- **The loop's contract is tested apart from its implementation**
  (`tests/agent/test_loop_contract.py`). Seeded random conversations go through `run_explainer` with
  a scripted `LLMProvider`, and each must end in bounds, answer every tool call once and in order,
  and never rewrite earlier history. The file knows nothing about the loop's internals, so it can
  also judge a rewrite of it.
- **Live contract tests** (`tests/tools/test_live_contracts.py`) assert only the *shape* of upstream
  responses — the failure mode that mocked tests structurally can't catch. They skip on 5xx/429.
- **Calendar tripwire:** `test_fomc_calendar_has_runway` fails 90 days before the static FOMC list
  runs out.
- **Write-up regression cases** (`tests/agent/test_quality.py`). Real bad explanations — starting
  with a DDOG write-up from 2026-09 — are pinned verbatim with the flags they must trip, alongside
  a clean example of the intended shape. To grow the set: run locally with `VOLX_SAVE_RUNS`, find
  offenders with `python scripts/quality_report.py runs.jsonl --show <flag>`, and add them here.
  These check the *checks*; they don't call the model, so prompt changes still need a live run.
