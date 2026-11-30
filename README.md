# Agentic Market Explainer

### A stock just moved. Was that unusual, and why?

Ask *"why is TSLA down?"* and an AI agent investigates. It decides what to pull from news,
earnings, analysts, options, sector and the wider market, then gives you ranked causes with links
to the news it cites. If the evidence doesn't point to a cause, it's told to say so.

**[▶ Try it live](https://market-explainer.com/)** (free, no sign-up) ·
[How it works](https://market-explainer.com/about) ·
[Run it locally](#quickstart)

<img width="1222" height="763" alt="Market Explainer answering why a stock moved: price chart, evidence tiles, ranked hypotheses and a cited explanation" src="https://github.com/user-attachments/assets/8d5fbb86-2ba6-4419-ad0b-90cb79a46b13" />

| 800+ | 30 | Under $2 | 480 |
|:---:|:---:|:---:|:---:|
| investigations in the first two months | peak daily users | LLM cost per 1,000 investigations ([measured](#running-cost)) | scored runs behind the [model choice](#model-evaluation-claude-vs-openai) |

Designed, built and run solo by [Sakthivel Baskaran](https://github.com/Sakthibats): product, agent,
backend, frontend, infrastructure and evaluation. Public since July 2026.

[![Backend: test & deploy](https://github.com/Sakthibats/Agentic-VolatilityExplainer/actions/workflows/docker-publish.yml/badge.svg)](https://github.com/Sakthibats/Agentic-VolatilityExplainer/actions/workflows/docker-publish.yml)
[![Frontend: lint & deploy](https://github.com/Sakthibats/Agentic-VolatilityExplainer/actions/workflows/frontend-deploy.yml/badge.svg)](https://github.com/Sakthibats/Agentic-VolatilityExplainer/actions/workflows/frontend-deploy.yml)
[![Live data contracts (weekly)](https://github.com/Sakthibats/Agentic-VolatilityExplainer/actions/workflows/live-contracts.yml/badge.svg)](https://github.com/Sakthibats/Agentic-VolatilityExplainer/actions/workflows/live-contracts.yml)

## Two real answers

**The company beat earnings. Why did the stock fall 16%?** (HPE, 24 Nov 2026, GPT-6 Luna)

> HPE closed at $40.19, down 16.3% today. It usually moves up to about 7.2% a day, so today's move
> is larger than usual for HPE, and very large by most stocks' standards. […]
>
> HPE’s drop most likely reflects investors’ concerns about margins in the earnings report, despite
> the EPS beat; the evidence is suggestive, not conclusive. A Nov. 24 headline explicitly connected
> the selloff with Q4 earnings and margin fears [1]. Broader tech weakness may also have
> contributed, but the available market data cannot show how much.

**"Why did LLY move today?" It didn't, and the answer says so.** (LLY, 27 Nov 2026, Claude Haiku 5.5)

> LLY closed at $1,392.38, up 0.0% today. It usually moves up to about 2.0% a day, so today's move
> is normal for LLY. […]
>
> LLY did not move meaningfully today. It closed essentially flat, which is ordinary for this stock,
> so no specific cause is needed. No recent catalyst lines up with today's session, and the last
> earnings report was a month ago. […]

In each, **code writes the first paragraph and the model writes the second**. On the site, `[1]`
links to the article. Both are quoted from
[saved eval runs](evals/results/2026-11-30-cost.jsonl) on recorded market data, shortened where
marked, and their figures were checked against the market. They're examples, not an accuracy score
([what is and isn't measured](#evaluation-and-safety-design)).

## What makes it different

- **Code decides whether a move is unusual.** It's measured against the stock's own volatility
  before any model runs, so calling a 1% dip a "crash" doesn't make it one.
- **The model can't make up a link.** It cites headlines by number, and the server turns each
  number into a real URL or removes it.
- **The agent is bounded.** It chooses what to pull from 8 market-data tools, in at most 7 turns,
  and can only finish through a structured answer.
- **Models are chosen by measurement.** One loop runs on OpenAI or Claude, and a replay harness
  scores both on the same recorded days. It found the production model cost 13x to 26x more than
  the alternatives.

**Where to go next**

| If you have | Read |
|---|---|
| 1 minute | [Try it live](https://market-explainer.com/) |
| 3 minutes | [How an investigation runs](#how-an-investigation-runs) and [Architecture](#architecture) |
| 10 minutes | [Reading the code](#reading-the-code-in-10-minutes), four files that carry the design |
| Longer | [Failure modes and controls](#evaluation-and-safety-design) · [Claude vs. OpenAI](#model-evaluation-claude-vs-openai) · [Running cost](#running-cost) · [Decision log](AGENTS.md) |

## How an investigation runs

```
"why is HPE down today?"
        ↓
  1. Check scope, resolve the ticker        no LLM unless it's needed
  2. Fetch price, volatility and events     always, in parallel
  3. Judge the move in code                 typical / elevated / unusual, per horizon
        → "what happened" reaches the reader here, before any model output
  4. Model picks the evidence               news? options? analysts? sector? macro?
  5. Model submits a structured answer      evidence tiles → ranked causes → "why", written last
        → the server turns [n] into real links and checks the write-up
```

## Architecture

```mermaid
flowchart LR
    U[Browser<br/>Next.js static export<br/>Cloudflare Pages] -- "POST /v1/analyze<br/>SSE stream" --> API
    U -- "GET /v1/tickers/{t}/history, /stats" --> API

    subgraph CR [FastAPI on Cloud Run]
        API[api/app.py<br/>each run is its own asyncio.Task] --> SVC[api/service.py<br/>scope gate · answer cache · never raises]
        SVC --> G[query/parsing.py<br/>guardrail + ticker resolution]
        SVC --> O[agent/orchestrator.py]
        O -- "first: prefetch in parallel, no LLM" --> P[price + realized vol<br/>events calendar]
        P -- "significance verdict<br/>+ 'what happened' overview" --> O
        O -- "then: ≤7 turns, a tool call forced every turn" --> C[(llm/ provider seam<br/>GPT-6 Luna · or Claude Haiku 5.5)]
        C -- "picks tools" --> T[tools/: news · options · analyst<br/>sector · macro · earnings]
        C -- "must end with" --> S[submit_analysis<br/>or flag_out_of_scope]
        S --> Q[agent/quality.py<br/>flags, never rewrites]
    end

    T --> D[(Finnhub · FRED · yfinance fallback)]
    T --> R[(Redis cache, optional)]
    Q --> L[(Supabase usage log, optional)]
```

Events stream to the browser in a fixed order: `step`* → `overview` (built by code) → `summary`*
(the model's "why") → exactly one `result` | `guardrail` | `error`. The full request lifecycle,
API contract, caching layers and deployment are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Reading the code in 10 minutes

Four files carry the design. Read them in this order:

| # | File | What to look for |
|---|---|---|
| 1 | [`api/schemas.py`](backend/volatility_explainer/api/schemas.py) | The contract. `AnalysisResult` is the whole answer, and the SSE events (`Step`, `Overview`, `SummaryProgress`, `Guardrail`, `ApiError`) are everything the browser can receive |
| 2 | [`agent/orchestrator.py`](backend/volatility_explainer/agent/orchestrator.py) | `run_explainer`, the loop: deterministic prefetch, at most 7 turns, tools on threads with timeouts, ending only through `submit_analysis` or `flag_out_of_scope`. The answer then goes through [`agent/answer.py`](backend/volatility_explainer/agent/answer.py): `[n]` citations resolved to real links by the server, and the schema re-applied with each repair reported |
| 3 | [`significance.py`](backend/volatility_explainer/significance.py) | Significance computed in code before any LLM call: `_RELATIVE_BANDS`, `assess_moves` and `describe_move`, the "what happened" paragraph the model never writes |
| 4 | [`tests/agent/test_orchestrator.py`](tests/agent/test_orchestrator.py) | How agent behaviour is pinned: a scripted fake model drives the real loop through turn limits, prose endings, hanging tools and invented citations |

Then, depending on interest: [`llm/base.py`](backend/volatility_explainer/llm/base.py) for the
vendor seam, [`agent/quality.py`](backend/volatility_explainer/agent/quality.py) for the write-up
checks, and [`evals/`](evals/README.md) for the model comparison. Paths are relative to
`backend/volatility_explainer/` except tests and evals.

## Evaluation and safety design

An LLM explaining market moves can fail in a few predictable ways. Each one is handled in code,
not left to the prompt, and each control is pinned by tests:

| Risk | Control | Where |
|---|---|---|
| The model calls a 1% move a "crash", or plays down an 18% drop | Significance is computed **in code** against the stock's own √time-scaled realized vol, plus an absolute floor. The model reads the verdict and can't override it. The user's wording is not treated as evidence | [`significance.py`](backend/volatility_explainer/significance.py), framing rule in [`agent/prompts.py`](backend/volatility_explainer/agent/prompts.py) |
| Invented sources or links | Headlines are numbered by the server. The model may only cite `[n]`, and the server turns each number into a real URL or removes it. A link can't come from the model | [`agent/answer.py`](backend/volatility_explainer/agent/answer.py) |
| Free-form or unparseable output | The only ways to end a run are the `submit_analysis` or `flag_out_of_scope` tool calls, so the answer always has a schema. If the model writes prose instead, the run returns `incomplete`; the prose is never parsed | [`agent/tool_schemas.py`](backend/volatility_explainer/agent/tool_schemas.py) |
| Runaway loops and spend | At most 7 turns, a 15 s timeout per tool, a small model on each vendor, layered caching and prompt caching | [`agent/orchestrator.py`](backend/volatility_explainer/agent/orchestrator.py) |
| Off-topic use or advice-seeking | A scope guardrail runs before any LLM call, and the model has its own out-of-scope exit. The product describes past price action only; it never gives signals or recommendations | [`query/parsing.py`](backend/volatility_explainer/query/parsing.py) |
| A data source fails | Every tool falls back to yfinance. Redis, Supabase, Finnhub and FRED are all optional, and `service.analyze()` never raises | [`tools/`](backend/volatility_explainer/tools/) |
| An upstream API silently changes shape | Live contract tests run weekly and on PRs that touch data code. A failed scheduled run opens an issue | [`tests/tools/test_live_contracts.py`](tests/tools/test_live_contracts.py) |
| A weak or misleading write-up | Plain-code checks score every explanation for known failure modes, including overstating the move, analyst consensus offered as a cause, uncited catalysts and invalid citations. The flags are logged per run and never alter the answer. Real bad write-ups are pinned as regression tests | [`agent/quality.py`](backend/volatility_explainer/agent/quality.py), [`tests/agent/test_quality.py`](tests/agent/test_quality.py) |
| A loop change breaks agent behaviour | Scripted fake Anthropic and OpenAI streams drive the whole loop in tests: tool choice, timeouts, turn limits, terminal tools, prose endings and citations. An API test checks that a client disconnect doesn't cancel the run | [`tests/agent/test_orchestrator.py`](tests/agent/test_orchestrator.py), [`tests/api/test_api.py`](tests/api/test_api.py) |

**Not done yet** (tracked in [AGENTS.md §7](AGENTS.md#7-open-questions--good-places-to-ideate)):
the eval below has no hand-labelled catalysts yet, so it measures grounding, structure, cost and
stability but not whether the model named the *true* cause. Rate limiting and a locked-down CORS
policy are planned for Phase 4.

## Model evaluation: Claude vs. OpenAI

The agent loop talks to models only through a thin provider seam
([`llm/`](backend/volatility_explainer/llm/)): one ~200-line adapter per vendor, and an
orchestrator that never imports a vendor SDK. Each adapter keeps its vendor's specifics:
Claude's explicit cache breakpoints and fine-grained tool streaming, and OpenAI's strict function
schemas with reasoning items sent back each turn. Visitors pick the vendor per run; the model
behind each vendor is server config, so which model runs in production comes down to measurement.

**Method.** [`evals/`](evals/) replays 40 recorded investigations through the unchanged
production loop: every data tool serves a fixture captured after a real trading day, and nothing
else changes. The cases mix notable moves, the day's top movers and calm control stocks, and each
case runs 3 times per model. All 480 runs cost **$1.82** in total. Every score is plain code, with
no judge model: [`evals/README.md`](evals/README.md) lists what each one measures.

| Metric (40 cases × 3 runs each) | Claude Haiku 4.5 *(production at the time)* | Claude Haiku 5.5 | GPT-6 Luna, reasoning low | GPT-6 Luna, reasoning off |
|---|---|---|---|---|
| Ended with a structured answer | 100% | 92% | 100% | 100% |
| Answer fits the schema (tile cap, ranked hypotheses) | 99% | 44% | 100% | 100% |
| Write-up with no quality flag | 8% | 88% | 88% | 88% |
| Explanation within the 40–70 words asked for | 12% | 87% | 92% | 92% |
| Invented citation tags (not `[n]`) | 8% | 1% | 0% | 0% |
| % and $ figures found in the tool data | 96% | 98% | 99% | 100% |
| Looked for news when the move was notable | 100% | 98% | 97% | 100% |
| Model time, median / p95 | 16.7 s / 23.7 s | 8.9 s / 10.6 s | 10.4 s / 12.8 s | 10.8 s / 12.9 s |
| **Cost per 1,000 investigations** *(warm cache, see [Running cost](#running-cost))* | **$13.11** | **$1.04** | **$0.50** | **$0.50** |

Full table, including tool counts and run-to-run stability: [`evals/results/2026-11-09.md`](evals/results/2026-11-09.md).

**What it found**
- **Haiku 4.5, then the production model, costs the most and writes the longest.** It runs 13× to 26×
  the price of the others, 88% of its explanations miss the requested length (almost all by
  running long), and 8% use citation tags like
  `[ref 3]` that the server can't turn into links.
- **Haiku 5.5 is cheaper and faster, but breaks the answer schema** on 56% of its completed runs (a fifth tile,
  or a missing hypothesis rank) and refused 9 in-scope questions as off-topic, 7 of them calm
  stocks where the honest answer was "nothing unusual". The schema breaks happen because Claude
  doesn't validate tool input when its input is streamed in fine-grained chunks. OpenAI's strict
  mode does validate, and both Luna arms produced no schema violations.
- **GPT-6 Luna was the cheapest and most consistent on these checks.** It was half the cost of
  Haiku 5.5, with comparable latency, and turning reasoning off changed nothing measurable here.
- **The eval also found two bugs.** First, the ticker fallback never worked on Haiku 4.5: the
  model wraps its JSON reply in a code fence and the parse error was swallowed. That's fixed.
  Second, after the close, yfinance's daily history lags the live quote, so "today" can be the
  previous day's move. That is now fixed in production: `tools/price.py` joins the live quote
  as today's close when the history doesn't have it yet. The eval keeps its own correction for
  fixtures recorded before the fix ([details](evals/README.md#how-a-case-is-replayed)).

**What changed.** Both Haiku 5.5 failures were fixed before switching: a clearer scope rule in
the prompt, and code that re-applies the answer contract (`answer.normalize_answer`: malformed entries
dropped, at most 4 tiles, hypotheses ranked by the order written). A re-run on the same 40 cases
([`2026-11-10.md`](evals/results/2026-11-10.md), one run each, $0.08) had Haiku 5.5 completing
100% of runs (up from 92%) and passing the schema check on 98% (up from 44%, mostly because the
code now repairs the answer). Claude runs moved to Haiku 5.5 on 2026-11-10, and GPT-6 Luna became
the default in the model picker.

**Caveats.** The cost row understates production: back-to-back runs kept the prompt cache warm, and
because each case ran three times, Luna read its own earlier repeats back from the cache (its first
repeat alone cost $0.62 per 1,000). [Running cost](#running-cost) controls for both. The
prompts were written and tuned against Claude, so vendor-specific prompt tuning
could move these numbers. The quality flags are regex heuristics with known false positives (for
example, a negated "out-of-the-ordinary" still counts as overstating). The "notable move" row
above counts some calm days as notable: capture picked its `move` group from the lagging daily
history, and about half of those were calm on the day replayed (the screener's top movers were
unaffected). Case sampling now leaves those out
([details](evals/README.md#how-a-case-is-replayed)). None of this measures
whether the model named the *true* catalyst; that needs hand-labelled cases and a judge model,
the next step in [`evals/README.md`](evals/README.md#next-steps-not-built). The model choice
above rests on cost, latency and structure; it should be revisited once accuracy is measured too.

```bash
python -m evals.run --models anthropic:claude-haiku-5-5,openai:gpt-6-luna@low \
    --cases 40 --repeats 3 --budget 5 --out evals/results/<date>.jsonl
python -m evals.report evals/results/<date>.jsonl --write
```

## Running cost

What the LLM costs per investigation, measured on 2026-11-30 and prorated to 1,000. GPT-6 Luna
and Claude Haiku 5.5 have **identical list prices** ($0.10 input, $0.50 output, $0.01 cache read
and $0.125 cache write per 1M tokens), so every dollar of difference below is a difference in
token counts.

**Method.** [`evals/cost.py`](evals/cost.py) ran 30 recorded investigations once per vendor under
each prompt-cache state, 120 runs in total, all completed, for $0.14. *Cold* means no earlier run
left a reusable cache, which is the norm for this site: about 13 investigations a day in its
first two months, against cache lifetimes of 5 minutes (Claude) and 30 minutes (OpenAI). *Warm* means steady traffic keeps
the system prompt and tool list cached.

| Mean per investigation | Luna, cold | Haiku 5.5, cold | Luna, warm | Haiku 5.5, warm |
|---|---:|---:|---:|---:|
| Uncached input tokens | 218 | 3,706 | 218 | 3,747 |
| Cache-write tokens | 6,454 | 7,844 | 1,901 | 0 |
| Cache-read tokens | 3,883 | 5,752 | 8,376 | 13,766 |
| Output tokens | 504 | 945 | 507 | 937 |
| **1 investigation** | **$0.00112** | **$0.00188** | **$0.00060** | **$0.00098** |
| **1,000 investigations** | **$1.12** | **$1.88** | **$0.60** | **$0.98** |
| 95% interval per 1,000 | $1.05 to $1.19 | $1.77 to $1.98 | $0.53 to $0.66 | $0.88 to $1.08 |
| Same tokens, no prompt caching, per 1,000 | $1.31 | $2.20 | $1.30 | $2.22 |

**What it shows**
- **1,000 investigations cost under $2 in every case measured**: $1.12 (Luna) to $1.88 (Claude)
  with a cold cache, $0.60 to $0.98 with a warm one. Claude costs about 1.65x Luna either way.
- **The gap is tokenization, not behaviour.** Both models take about 1.75 turns and write about
  2,300 characters of answer JSON, but Claude's final answer is about 850 tokens against Luna's
  460. The same system prompt counts as 3,777 tokens against 2,510, and the tool list as 4,202
  against 2,116 (both from each vendor's token-count endpoint; Claude's tool figure includes the preamble
  Anthropic adds to tool requests).
- **The fixed prompt is the biggest cost when the cache is cold.** Writing the system
  prompt and tool list to the cache on turn 1 is about half of the cold cost on either vendor.
- **Caching pays even when cold**, because turn 2 reads what turn 1 wrote: about 15% off cold,
  about 55% off warm.
- **Calm stocks are cheaper.** A run that answers in one turn skips the tool round: $0.82 (Luna)
  and $1.41 (Claude) per 1,000 cold, against $1.23 and $2.05 for two turns.

### Keeping token cost down

Already in place:

| Strategy | Effect |
|---|---|
| A small model on each vendor | Haiku 4.5 to 5.5 cut the cost per run about 12x in the [model evaluation](#model-evaluation-claude-vs-openai) |
| The cheaper vendor is the default | Luna costs about 40% less than Claude for the same work |
| Prompt caching on the system prompt and tool list | 15% (cold) to 55% (warm) off, measured above |
| Price and events fetched before the first turn | Saves a model round trip on nearly every run |
| Scope gate and ticker resolution in code | Most off-topic queries never reach a model |
| Final-answer cache, 15 min, per vendor | A repeat of a bare-ticker query costs $0 |
| At most 7 turns and 2,000 output tokens a turn, plus reasoning headroom on Luna | Bounds the worst case; the dearest measured run was $0.0023 |

Not built yet. Savings are per 1,000 investigations, calculated from the measured token counts
rather than measured:

| Strategy | Luna | Claude | Trade-off |
|---|---:|---:|---|
| Cache the fixed prompt for longer than the default | $0.12 to $0.40 cold (12 h) | none yet (1 h breaks even near 13 Claude runs a day) | Luna needs explicit cache breakpoints, so only the fixed prompt pays the 2.5x write. The range depends on traffic and on whether a read renews the 12 hours |
| Trim the system prompt and tool descriptions by 25% | $0.15 cold, $0.02 warm | $0.26 cold, $0.03 warm | Every rule there fixes a known failure, so each cut has to pass the eval |
| Ask for 20% less output (shorter tiles, caveats) | $0.05 | $0.09 | Less evidence on the page |
| Cache Claude's turn-1 data too (a second breakpoint) | n/a (automatic) | $0.05 | One more cache write on runs that end in one turn |
| Write calm-day answers in code, no LLM | $0.82 per 1,000 calm runs, cold | $1.41 per 1,000 calm runs, cold | Loses the "nothing unusual, but here's the context" write-up |
| Raise the 15-minute answer cache | 10% per 10 points of hit rate | same | Staler answers during market hours |

Turning Luna's reasoning off would save almost nothing: it averaged 0 to 7 reasoning tokens a run. Batch and
flex pricing are half price, but batch can't stream an answer a visitor is waiting for and flex
trades away latency, so neither suits the live path.

**Caveats.** Replay runs use real tool data but not real traffic: the mix of moves and calm days is
the eval's, not the site's, and the cold runs add about 50 tokens to force a cold cache. Vendors
may keep a cache longer than its minimum, so cold is the upper figure. Only LLM tokens are
counted: not hosting, not the data APIs, and not the rare ticker lookup that needs a model.
Reproduce it with:

```bash
python -m evals.cost run --models anthropic:claude-haiku-5-5,openai:gpt-6-luna@low \
    --cases 30 --budget 0.30 --out evals/results/<date>-cost.jsonl
python -m evals.cost report evals/results/<date>-cost.jsonl --write
```

## Engineering decisions

- **Deterministic before agentic.** Price data and the event calendar are fetched in parallel
  before the first model call. They're added to the conversation as if the model had requested
  them, which saves an LLM round trip.
- **The write-up runs in reasoning order.** The "what happened" paragraph is templated in code and
  streams within seconds. The model's "why" is the last field of the schema, so it's written
  *after* the evidence tiles and ranked hypotheses it summarises.
- **Runs survive a closed tab.** Each investigation runs as its own task and streams over SSE. An
  abandoned run still finishes and fills the cache.
- **Cheap to run.** Under $2 of LLM spend per 1,000 investigations
  ([measured](#running-cost)). Free data sources work with no paid keys, the backend scales to zero, and
  caching happens at four layers.
- **Every tradeoff is written down.** [AGENTS.md](AGENTS.md) holds the decision log, each entry
  with why, cost and when to revisit, plus the invariants the code must keep.

## Quickstart

Run it locally in two terminals. Needs Python ≥ 3.11 and Node ≥ 20.9.

**1. Backend** (http://localhost:8080):

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env              # set OPENAI_API_KEY and/or ANTHROPIC_API_KEY; the rest is optional
pytest -q                         # offline, no keys needed
uvicorn volatility_explainer.api.app:app --reload --port 8080
```

**2. Frontend** (http://localhost:3000, calls the backend on `:8080` by default):

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000 and ask about a ticker. The model picker in the query bar defaults
to OpenAI, so switch it to Claude if you only set `ANTHROPIC_API_KEY`.

Only an LLM key is required. Without `FINNHUB_API_KEY` and `FRED_API_KEY` every tool falls back
to yfinance; without `REDIS_URL` nothing is cached across runs; without the Supabase settings no
usage is logged. A `REDIS_URL` shared with a deployed instance shares its cache too, so a local
code change may not show for a ticker until its cached data expires (15 minutes for prices).

Without the frontend, stream an investigation straight from the API (`provider` is `openai` or
`anthropic`; if omitted, `LLM_PROVIDER` decides, default `anthropic`):

```bash
curl -N -X POST localhost:8080/v1/analyze -H 'content-type: application/json' \
     -d '{"query": "why is TSLA down", "provider": "openai"}'
```

Or run the backend image instead of step 1: `docker compose up --build` (serves on `:8080`).

To check write-up quality, save runs while you use the app, then summarise their quality flags:

```bash
VOLX_SAVE_RUNS=runs.jsonl uvicorn volatility_explainer.api.app:app --port 8080
python scripts/quality_report.py runs.jsonl            # add --show <flag> to read offenders
```

## Documentation

Each kind of information lives in one place:

| Doc | Read it for |
|---|---|
| [AGENTS.md](AGENTS.md) | The project brief: goals, invariants, decision log, open questions, a file-by-file repo map, and where to change things. Start here to work on the code, whether you're a person or an AI assistant |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Request lifecycle, the `/v1` API and SSE contract, caching, deployment, configuration |
| [docs/ROADMAP.md](docs/ROADMAP.md) | What's next, known security and code-quality debt, and what's out of scope |
| [evals/README.md](evals/README.md) | How the model comparison works and what each score measures |
| [docs/sql/](docs/sql/) | Supabase schema changes to run by hand **before** deploying the code that needs them |
| [PRIVACY.md](PRIVACY.md) | What gets logged |

## Stack

| Layer | Choice |
|---|---|
| Agent | GPT-6 Luna or Claude Haiku 5.5 via the `llm/` seam, tool-use loop (max 7 turns), streaming, prompt caching |
| API | FastAPI + `sse-starlette`, versioned `/v1`, fully async |
| Frontend | Next.js 16 (App Router) + React 19 + Tailwind v4 + shadcn/ui, static export |
| Data | Finnhub (quotes, news), FRED (macro), yfinance (history, options, analyst, sector, fallback) |
| Cache / analytics | Redis (optional) · Supabase usage log (optional) · GA4 |
| Quality | pytest · ruff · eslint · tsc · weekly live contract tests · heuristic write-up checks · replay eval harness (`evals/`) |
| Deploy | GitHub Actions → Docker Hub → Cloud Run (backend) · Cloudflare Pages (frontend) |

---

Market Explainer describes past price action for information and education. It is not financial
advice.
