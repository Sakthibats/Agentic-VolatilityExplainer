# Agentic Market Explainer

**Ask why a stock moved. An AI agent investigates and answers with ranked causes and linked sources.**

It works out whether the move was unusual, decides what to check (news, earnings, analysts, options,
sector, the wider market), and explains the likely causes. If nothing explains the move, it's told
to say so.

**[▶ Try it live](https://market-explainer.com/)** (free, no sign-up) ·
[How it works](https://market-explainer.com/about) ·
[Evaluation report](docs/EVALUATION.md) ·
[Run it locally](#run-it-locally)

<img width="1222" height="763" alt="Market Explainer answering why a stock moved: price chart, evidence tiles, ranked hypotheses and a cited explanation" src="https://github.com/user-attachments/assets/8d5fbb86-2ba6-4419-ad0b-90cb79a46b13" />

| 800+ | 30 | Under $2 | 480 |
|:---:|:---:|:---:|:---:|
| investigations in the first two months | peak daily users | LLM cost per 1,000 investigations ([measured](docs/EVALUATION.md#running-cost-2026-11-30)) | scored runs behind the [model choice](docs/EVALUATION.md#model-comparison-2026-11-09) |

Designed, built and run solo by [Sakthivel Baskaran](https://github.com/Sakthibats): product, agent,
backend, frontend, infrastructure and evaluation. Public since July 2026.

[![Backend: test & deploy](https://github.com/Sakthibats/Agentic-VolatilityExplainer/actions/workflows/docker-publish.yml/badge.svg)](https://github.com/Sakthibats/Agentic-VolatilityExplainer/actions/workflows/docker-publish.yml)
[![Frontend: lint & deploy](https://github.com/Sakthibats/Agentic-VolatilityExplainer/actions/workflows/frontend-deploy.yml/badge.svg)](https://github.com/Sakthibats/Agentic-VolatilityExplainer/actions/workflows/frontend-deploy.yml)
[![Live data contracts (weekly)](https://github.com/Sakthibats/Agentic-VolatilityExplainer/actions/workflows/live-contracts.yml/badge.svg)](https://github.com/Sakthibats/Agentic-VolatilityExplainer/actions/workflows/live-contracts.yml)

## Example answer

**HPE beat earnings. Why did the stock fall 16%?** (24 Nov 2026, GPT-6 Luna)

> HPE closed at $40.19, down 16.3% today. It usually moves up to about 7.2% a day, so today's move
> is larger than usual for HPE, and very large by most stocks' standards. […]
>
> HPE’s drop most likely reflects investors’ concerns about margins in the earnings report, despite
> the EPS beat; the evidence is suggestive, not conclusive. A Nov. 24 headline explicitly connected
> the selloff with Q4 earnings and margin fears [1]. Broader tech weakness may also have
> contributed, but the available market data cannot show how much.

Code writes the first paragraph and the model writes the second. On the site, `[1]` links to the
article. This is one [saved eval run](evals/results/2026-11-30-cost.jsonl), shortened where marked;
it's an example, not an accuracy score.

## How it works

```mermaid
flowchart LR
    Q["Question"] --> G["Check scope,<br/>find the ticker"]
    G --> P["Fetch price<br/>and events"]
    P --> S["Judge the move<br/>against the stock's<br/>own volatility"]
    S --> M{{"Model picks<br/>evidence"}}
    M <--> T["News · options · analysts<br/>sector · macro"]
    M --> A["Structured answer:<br/>evidence, ranked causes,<br/>explanation"]
    A --> C["Resolve citations,<br/>check the write-up"]
```

The model does two things: it picks the evidence and writes the answer. The other steps are plain
code, and progress streams to the browser throughout.

The backend is FastAPI on Google Cloud Run and the frontend is a static Next.js site on Cloudflare
Pages. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) has the full request lifecycle, API and caching.

## Engineering highlights

- **Code decides whether a move is unusual.** It's measured against the stock's own volatility
  before any model runs, so calling a 1% dip a "crash" doesn't make it one.
- **The model can't make up a link.** It cites headlines by number, and the server turns each number
  into a real URL or removes it.
- **The agent is bounded.** It chooses from 8 market-data tools, in at most 7 turns, and can only
  finish through a structured answer or an out-of-scope exit.
- **No vendor lock-in.** One hand-written loop, with no agent framework, runs on OpenAI or Claude
  through a thin adapter for each. Visitors can switch between them.
- **It keeps working when a data source fails.** Every tool falls back to yfinance, and weekly tests
  against the real APIs catch upstream changes.
- **Agent behaviour is tested offline.** Scripted fake model streams drive the real loop through turn
  limits, hanging tools, prose endings and invented citations.

Each known way this kind of app fails, and the control for it, is listed in
[Failure modes and controls](docs/ARCHITECTURE.md#failure-modes-and-controls). The reasoning behind
each design choice, with its cost, is in the
[decision log](AGENTS.md#6-decision-log--why-it-is-the-way-it-is).

## Evaluation

A [replay harness](evals/README.md) runs recorded trading days through the production loop and scores
every answer in plain code. The main comparison was 40 cases, three runs each, on four model setups.

- **It changed the production model.** Claude Haiku 4.5 cost 12x to 20x more than the alternatives,
  and 88% of its explanations missed the requested length.
- **It caught problems before the switch.** Haiku 5.5 was cheap and fast, but only 44% of its answers
  fit the schema and it refused some valid questions. After two fixes, 98% fit and every run
  completed.
- **It picked the default.** GPT-6 Luna was the cheapest and most consistent.

**What it doesn't show yet:** whether the model named the *true* cause. That needs hand-labelled
cases, which are the next step. The [evaluation report](docs/EVALUATION.md) has the full tables,
method and caveats.

## Tech stack

| Layer | Choice |
|---|---|
| Agent | GPT-6 Luna or Claude Haiku 5.5, streaming tool use, prompt caching |
| Backend | Python, FastAPI (async), server-sent events, Pydantic |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind v4, shadcn/ui |
| Data | Finnhub, FRED, yfinance |
| Storage | Redis cache, Supabase usage log (both optional) |
| Quality | pytest, ruff, eslint, tsc, weekly live API tests, replay evals |
| Deployment | GitHub Actions, Docker, Google Cloud Run, Cloudflare Pages |

## Run it locally

You need Python 3.11+, Node 20.9+ and an OpenAI or Anthropic API key. Everything else is optional.

**Backend** (http://localhost:8080):

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env              # set OPENAI_API_KEY and/or ANTHROPIC_API_KEY
pytest -q                         # offline, no keys needed
uvicorn volatility_explainer.api.app:app --reload --port 8080
```

**Frontend** (http://localhost:3000), in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

The model picker defaults to OpenAI, so switch it to Claude if you only set `ANTHROPIC_API_KEY`.
To run the backend in Docker instead, use `docker compose up --build`. All settings are in
[Configuration](docs/ARCHITECTURE.md#configuration).

## Find your way around

```
backend/volatility_explainer/   the API, agent loop, model adapters and data tools
frontend/                       the Next.js site
evals/                          replay harness, recorded market data and results
tests/                          offline tests, plus live API checks
docs/                           architecture, evaluation report, roadmap
```

**To read the code in ten minutes**, open these four files in order:

1. [`api/schemas.py`](backend/volatility_explainer/api/schemas.py): the contract, covering everything the browser can receive.
2. [`agent/orchestrator.py`](backend/volatility_explainer/agent/orchestrator.py): the agent loop. Start at `run_explainer`.
3. [`significance.py`](backend/volatility_explainer/significance.py): how code decides whether a move is unusual.
4. [`tests/agent/test_orchestrator.py`](tests/agent/test_orchestrator.py): how the agent's behaviour is pinned.

**For more depth:** [architecture](docs/ARCHITECTURE.md) ·
[evaluation report](docs/EVALUATION.md) · [roadmap and known debt](docs/ROADMAP.md) ·
[project brief and file-by-file map](AGENTS.md) · [privacy](PRIVACY.md)

---

Market Explainer describes past price action for information and education. It is not financial
advice.
