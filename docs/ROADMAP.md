# Roadmap

What's next, the known debt, and what is deliberately out of scope. Goals and the reasoning
behind these choices are in [AGENTS.md](../AGENTS.md).

## Where it came from

The project started as a Streamlit monolith and was migrated to the current FastAPI + Next.js
stack in four phases (0–3: repo restructure, `/v1` API, async backend, new frontend), all done.
Phase 4 is next.

## Phase 4 — metering and rate limiting (next, not started)

The goal is to make freemium a *configuration change later*, not a rearchitecture — without
building payments now.

- **Rate-limit middleware** — a Redis token bucket per session/IP, starting **log-only** (or with
  generous limits); a no-op without Redis, like the other optional infrastructure.
- **Global spend guard** — a daily ceiling on LLM calls, since every investigation costs money.
- **Usage ledger** — a per-investigation record (session, ticker, tokens, cost estimate) in
  Supabase. The existing `query_log` is analytics; the ledger is the future billing source of truth.
- **`billing/` module boundary** — an empty-for-now package that the ledger and limits report
  through, so a payment provider can be slotted in later.
- **Tighten CORS** from `*` to the frontend origin.
- ~~Buy-me-a-coffee link~~ — already shipped (`frontend/components/support-button.tsx`).

## Candidates after Phase 4

Ordered roughly by value to the portfolio goal. None are committed.

1. **Eval labels and a judge** — the replay harness and automatic scorers exist (`evals/`); add
   hand-labelled catalysts and a judge model to score catalyst recall, abstention and calibration.
2. **Structured observability** — structured logs and a per-run `run` event are in place
   (`observability.py`); next are log-based dashboards (cost per day, incomplete rate, flag rates)
   and per-turn traces.
3. **Real MCP server** — expose `tools/` over MCP for external clients.
4. **Historical IV rank** — replace the intra-chain IV percentile with a proper 52-week rank
   (needs stored IV history).
5. **Typed contract** — generate `frontend/lib/api.ts` from the OpenAPI schema, or add a contract test.
6. **Product breadth** — crypto and FX coverage, multi-ticker comparisons, persistent query history.

## Known debt

From a grep-based scan plus targeted reading, not a full audit. Paths are relative to
`backend/volatility_explainer/`.

### Security and spend

| Severity | Issue | Fix |
|---|---|---|
| 🟠 Medium | No rate limiting on `POST /v1/analyze`: every call can trigger paid LLM turns, with no bound per client or per day | Phase 4: token bucket + daily spend guard |
| 🟡 Low | CORS is `allow_origins=["*"]` in `api/app.py` | Phase 4: the frontend origin only |
| 🟡 Low | `SUPABASE_KEY` is expected to be the `service_role` key. Safe only because `analytics/supabase_logger.py` runs server-side; client-side, it would bypass Row Level Security | A warning comment next to the setting in `config.py` |
| 🟡 Low | Raw query text is logged to Supabase. Free text could contain personal data | A retention policy (TTL on `query_log`) or drop the raw `query` column |
| 🟠 Medium | GA4 (`frontend/components/analytics.tsx`) sets cookies (`_ga`, up to two years) on first load with no consent. EU/UK rules generally require opt-in consent for analytics cookies. Disclosed in PRIVACY.md, not consented. The app's own data needs no consent: the anonymous ID is in memory only, and the country is looked up server-side | Preferred: replace GA4 with Cloudflare Web Analytics (free, no cookies, no banner, shows countries; one toggle on the Pages project), then delete `analytics.tsx` and the GA section of PRIVACY.md. Alternatives: Consent Mode with storage denied by default (cookieless pings, a legal grey area), or a consent banner that loads GA4 only after "accept" |

### Correctness and code quality

The first five are pinned by strict expected-failure tests in `tests/agent/test_loop_contract.py`.

| Severity | Issue | Fix |
|---|---|---|
| 🟠 Medium | If the model calls a tool for another ticker (easy to prompt: "why did AAPL drop when MSFT didn't?"), that ticker's data is cached under the run's ticker, in Redis too: up to 4 hours for news, 12 for analysts. Later readers get the wrong company's data (`agent/orchestrator.py` `_execute_tool`) | Refuse a call whose ticker isn't the run's, and cache nothing for it |
| 🟠 Medium | A tool that reports an upstream failure as `{"error": ...}` has that failure cached for its full TTL, so one blip hides the news for up to 4 hours. A tool that raises isn't cached (`_fetch_with_cache`) | Don't cache a result with an `error` key |
| 🟠 Medium | One wrong-typed field in the model's answer (a null title, a number as evidence) fails the whole paid run. On a bare-ticker run the bad answer is also cached, so it fails for the next readers for up to 15 minutes (`agent/answer.py` `normalize_answer`, `api/service.py`) | Coerce or drop wrong-typed fields in `normalize_answer`, reported as a repair |
| 🟡 Low | On Claude, an answer cut off by the token limit arrives without its explanation but counts as `complete`, and is cached. The OpenAI adapter drops such a call | Treat a `submit_analysis` with no explanation as `incomplete` |
| 🟢 Low | An emoji the model writes as two `\u` escapes breaks the SSE stream if a chunk ends between them (`_partial_json_string`) | Trim a trailing unpaired surrogate |
| 🟠 Medium | Eval fixtures from before 2026-11-13 mostly hold stale longer horizons and sector moves; `replay.normalize_price` corrects only the 1-day move ([details](EVALUATION.md#the-main-limitation-no-causal-ground-truth)) | Label later fixtures, or correct these before labelling |
| 🟡 Low | `get_macro` prefers FRED's VIX, which is published a day late. It is dated, so not misleading, but yfinance already has the latest session | Prefer yfinance's VIX, with FRED as the fallback |
| 🟢 Low | The About page roadmap says query history is "In progress" and crypto and multi-ticker are "Planned"; nothing here commits to them | Reword or remove |
| 🟡 Low | The `query_log` table isn't defined in the repo, only later changes (`docs/sql/`). A fresh Supabase project can't be rebuilt, and nothing checks the logger's payload against the table | A full `create table` in `docs/sql/`; Supabase CLI migrations later |
| 🟢 Low | `frontend/lib/api.ts` mirrors `api/schemas.py` by hand, with no drift check | Candidate 5 |

### Checked and clean

- No `eval`/`exec`/`pickle.load`/`os.system`/`shell=True`, no `verify=False`, no bare `except:`.
- No SQL injection surface: the only DB write uses the Supabase client's parameterized `.insert()`.
- No hardcoded secrets: `.env` is gitignored and was never committed; keys load via
  `pydantic-settings` + `SecretStr` and are never printed. The GA4 ID in
  `frontend/components/analytics.tsx` is public by design.
- No stored-XSS path: React escapes by default, there is no `dangerouslySetInnerHTML`, and
  `components/md.tsx` renders only `**bold**` and `[n]` citations from model output.

## Explicitly out of scope

- Payment collection (Stripe etc.). The planned progression is coffee link → freemium daily credits
  → credit packs + subscription tiers, and only once usage justifies it.
- Accounts and authentication.
- Telegram / Slack adapters (removed from scope 2026-07-27).
