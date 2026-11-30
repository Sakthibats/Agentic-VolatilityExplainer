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
| investigations in the first two months | peak daily users | LLM cost per 1,000 investigations ([measured](docs/EVALUATION.md#running-cost-2026-11-30)) | scored runs behind the [model choice](docs/EVALUATION.md#model-comparison-2026-11-09) |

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
  scores both on the same recorded days. It found the production model cost 12x to 20x more than
  the alternatives.

**Where to go next**

| If you have | Read |
|---|---|
| 1 minute | [Try it live](https://market-explainer.com/) |
| 3 minutes | [How an investigation runs](#how-an-investigation-runs) and [Architecture](#architecture) |
| 10 minutes | [Reading the code](#reading-the-code-in-10-minutes), four files that carry the design |
| Longer | [Failure modes and controls](#evaluation-and-safety-design) · [Evaluation report](docs/EVALUATION.md) · [Decision log](AGENTS.md) |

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
the eval has no hand-labelled catalysts yet, so it measures grounding, structure, cost and
stability but not whether the model named the *true* cause. Rate limiting and a locked-down CORS
policy are planned for Phase 4.

## Model evaluation: Claude vs. OpenAI

The agent loop reaches models only through a thin provider seam
([`llm/`](backend/volatility_explainer/llm/)), so "which model?" is a measured question. A harness
([`evals/`](evals/README.md)) replays recorded trading days through the unchanged production loop
and scores every answer in plain code: 40 cases, three runs each, four model setups, 480 runs.

- **The production model at the time, Claude Haiku 4.5, was the most expensive** (12× to 20× the
  others) and the wordiest: 88% of its explanations missed the requested length.
- **Haiku 5.5 was cheap and fast but broke the answer schema** and refused some in-scope questions.
  Both were fixed, re-measured, and Claude runs moved to it.
- **GPT-6 Luna was the cheapest and most consistent**, so it became the default.

**The main limitation:** there are no hand-labelled causes yet, so none of this shows whether the
model named the *true* one. The figure check catches numbers that appear nowhere in the data, not a
real number attached to the wrong fact. Labelling is the next step.

Full tables, method and caveats: **[Evaluation report](docs/EVALUATION.md)**.

## Running cost

**Under $2 of model cost per 1,000 investigations**, measured over 120 replayed runs: $1.12 (Luna)
to $1.88 (Haiku 5.5) when the prompt cache is cold, as at this site's traffic, and $0.60 to $0.98
when it's warm. Both vendors list the same prices; Claude's tokenizer counts more tokens for the
same text. Hosting and data APIs are not included.

The [report](docs/EVALUATION.md#running-cost-2026-11-30) has the token breakdown, how the earlier
figures relate ([which to use](docs/EVALUATION.md#which-cost-figure-to-use)), and the
[ways to trim it](docs/EVALUATION.md#keeping-token-cost-down), built and not.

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
  ([measured](docs/EVALUATION.md#running-cost-2026-11-30)). Free data sources work with no paid keys, the backend scales to zero, and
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
| [docs/EVALUATION.md](docs/EVALUATION.md) | The evaluation report: model comparison, running cost, what the tests cover, and what isn't measured. The only place these figures are maintained |
| [evals/README.md](evals/README.md) | How to run the eval harness and what each score measures |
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
