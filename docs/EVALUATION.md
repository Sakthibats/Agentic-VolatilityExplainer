# Evaluation report

The one place for this project's evaluation, cost and test figures. The README and the website's
About page quote headlines from here and link back; if they disagree with this page, this page is
right. Raw runs are committed in [`evals/results/`](../evals/results/). How to run the harness, and
what each scorer does, is in [`evals/README.md`](../evals/README.md).

## Summary

| Question | Answer | From |
|---|---|---|
| Does each model finish with a valid, structured answer? | Luna: every run. Haiku 5.5: 92%, then 100% after two fixes | [Model comparison](#model-comparison-2026-11-09) |
| Do the figures it writes appear in the data it was shown? | 96% to 100%, depending on the model | [Model comparison](#model-comparison-2026-11-09) |
| What does it cost? | Under $2 per 1,000 investigations: $1.12 (Luna) to $1.88 (Haiku 5.5) cold, $0.60 to $0.98 warm | [Running cost](#running-cost-2026-11-30) |
| **Does it name the true cause?** | **Not measured yet** | [Main limitation](#the-main-limitation-no-causal-ground-truth) |

## The main limitation: no causal ground truth

Every score here is computed in plain code from the answer and the data the model was shown. That
makes it repeatable, and it bounds what can be claimed:

- **No labelled causes.** Nothing here knows why a stock really moved. A fluent, well-structured,
  fully cited answer can still name the wrong catalyst and score perfectly.
- **The figure check is a lower bound.** It catches a number that appears nowhere in the tool data.
  It can't catch a real number attached to the wrong fact.
- **The recorded data can itself be wrong.** Until mid-November 2026, yfinance's daily history was
  usually a day behind when fixtures were recorded. Replay corrects the 1-day move, but not the
  longer horizons or the sector comparison: 181 of 338 recorded sector comparisons hold the
  previous day's move (fixed in the tool on 2026-11-30, but fixtures keep what was recorded). All 40 cases in the 2026-11-09 and 2026-11-10 runs, and 17 of the 30 in the
  cost run, use fixtures from before 2026-11-13. Cost, structure, speed and length don't depend on
  it, and the figure check compares against whatever was shown, so those results stand. The
  *content* of those answers is not evidence of accuracy. Two of them were published as examples
  with wrong market figures and have been replaced.

What closes it: hand-labelled cases (about 40), then a judge that scores whether the labelled cause
is ranked first or in the top three, whether calm stocks get "no clear cause", and whether "high"
confidence is right more often than "low". The labels should come from fixtures recorded after the
lag, or with the sector and longer horizons corrected. Steps:
[`evals/README.md`](../evals/README.md#next-steps-not-built).

## Which cost figure to use

Three experiments have produced cost figures. They answer different questions:

| Experiment | Design | Per 1,000 | Use it for |
|---|---|---:|---|
| [2026-11-09](../evals/results/2026-11-09.md) model comparison | 40 cases × 3 runs × 4 setups, back to back | As recorded: Haiku 4.5 $13.11, Haiku 5.5 $1.04, Luna $0.50. First run only: $12.55, $1.04, $0.62 | Comparing models in the same conditions |
| [2026-11-10](../evals/results/2026-11-10.md) re-run after fixes | Same 40 cases, mostly one run each | Haiku 5.5 $1.12, Luna $0.63 (warm) | Checking the Haiku 5.5 fixes |
| [2026-11-30](../evals/results/2026-11-30-cost.md) running cost | 30 cases × 1 run, with the prompt cache forced cold, then warm | Cold: Haiku 5.5 $1.88, Luna $1.12. Warm: $0.98, $0.60 | **Budgeting. This is the figure to quote** |

So the switch from Haiku 4.5 took the cost from about $13 to under $2 per 1,000 in every case
measured since. Haiku 4.5 was measured warm only, so $13.11 to $1.12 is the like-for-like pair for
Haiku 5.5, both from warm runs.

They agree once two effects are separated:

1. **Repeats.** In the 2026-11-09 run OpenAI cached whole prompts, so repeats 2 and 3 of a case read
   repeat 1 back: $0.62, then $0.45, then $0.43, averaging the recorded $0.50. Claude caches only
   the system prompt and tools here, so its repeats cost the same ($1.04, $1.03, $1.05). The table
   below uses the first run of each case.
2. **Cache state.** Both early runs were back to back, so the cache was warm. Their first-run
   figures ($1.04 and $0.62) are close to the warm figures measured later ($0.98 and $0.60). Real
   traffic is sparse and mostly finds a cold cache, which costs almost twice as much.

$1.12 appears twice by coincidence: Haiku 5.5 on 2026-11-10 (warm) and Luna on 2026-11-30 (cold).

## Model comparison (2026-11-09)

The agent loop talks to models only through a thin provider seam
([`llm/`](../backend/volatility_explainer/llm/)): one ~200-line adapter per vendor, and an
orchestrator that never imports a vendor SDK. Each adapter keeps its vendor's specifics:
Claude's explicit cache breakpoints and fine-grained tool streaming, and OpenAI's strict function
schemas with reasoning items sent back each turn. Visitors pick the vendor per run; the model
behind each vendor is server config, so which model runs in production comes down to measurement.

**Method.** [`evals/`](../evals/) replays 40 recorded investigations through the unchanged
production loop: every data tool serves a fixture captured after a real trading day, and nothing
else changes. The cases mix notable moves, the day's top movers and calm control stocks, and each
case runs 3 times per model. All 480 runs cost **$1.82** in total. Every score is plain code, with
no judge model: [`evals/README.md`](../evals/README.md) lists what each one measures.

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
| Cost per 1,000, first run of each case, warm cache *(for comparing models; [don't budget from it](#which-cost-figure-to-use))* | $12.55 | $1.04 | $0.62 | $0.63 |

Full table, including tool counts and run-to-run stability: [`evals/results/2026-11-09.md`](../evals/results/2026-11-09.md).

**What it found**
- **Haiku 4.5, then the production model, costs the most and writes the longest.** It runs 12× to 20×
  the price of the others, 88% of its explanations miss the requested length (almost all by
  running long), and 8% use citation tags like
  `[ref 3]` that the server can't turn into links.
- **Haiku 5.5 is cheaper and faster, but breaks the answer schema** on 56% of its completed runs (a fifth tile,
  or a missing hypothesis rank) and refused 9 in-scope questions as off-topic, 7 of them calm
  stocks where the honest answer was "nothing unusual". The schema breaks happen because Claude
  doesn't validate tool input when its input is streamed in fine-grained chunks. OpenAI's strict
  mode does validate, and both Luna arms produced no schema violations.
- **GPT-6 Luna was the cheapest and most consistent on these checks.** It was 40% cheaper than
  Haiku 5.5, with comparable latency, and turning reasoning off changed nothing measurable here.
- **The eval also found two bugs.** First, the ticker fallback never worked on Haiku 4.5: the
  model wraps its JSON reply in a code fence and the parse error was swallowed. That's fixed.
  Second, after the close, yfinance's daily history lags the live quote, so "today" can be the
  previous day's move. That is now fixed in production: `tools/price.py` joins the live quote
  as today's close when the history doesn't have it yet. The eval keeps its own correction for
  fixtures recorded before the fix ([details](../evals/README.md#how-a-case-is-replayed)).

**What changed.** Both Haiku 5.5 failures were fixed before switching: a clearer scope rule in
the prompt, and code that re-applies the answer contract (`answer.normalize_answer`: malformed entries
dropped, at most 4 tiles, hypotheses ranked by the order written). A re-run on the same 40 cases
([`2026-11-10.md`](../evals/results/2026-11-10.md), one run each, $0.08) had Haiku 5.5 completing
100% of runs (up from 92%) and passing the schema check on 98% (up from 44%, mostly because the
code now repairs the answer). Claude runs moved to Haiku 5.5 on 2026-11-10, and GPT-6 Luna became
the default in the model picker.

**Caveats.** The prompts were written and tuned against Claude, so vendor-specific prompt tuning
could move these numbers. The quality flags are regex heuristics with known false positives (for
example, a negated "out-of-the-ordinary" still counts as overstating). The "notable move" row
above counts some calm days as notable: capture picked its `move` group from the lagging daily
history, and about half of those were calm on the day replayed (the screener's top movers were
unaffected). Case sampling now leaves those out
([details](../evals/README.md#how-a-case-is-replayed)). The model choice
rests on cost, latency and structure; see [the main limitation](#the-main-limitation-no-causal-ground-truth).

```bash
python -m evals.run --models anthropic:claude-haiku-5-5,openai:gpt-6-luna@low \
    --cases 40 --repeats 3 --budget 5 --out evals/results/<date>.jsonl
python -m evals.report evals/results/<date>.jsonl --write
```

## Running cost (2026-11-30)

What the LLM costs per investigation, measured on 2026-11-30 and prorated to 1,000. GPT-6 Luna
and Claude Haiku 5.5 have **identical list prices** ($0.10 input, $0.50 output, $0.01 cache read
and $0.125 cache write per 1M tokens), so every dollar of difference below is a difference in
token counts.

**Method.** [`evals/cost.py`](../evals/cost.py) ran 30 recorded investigations once per vendor under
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
| A small model on each vendor | Haiku 4.5 to 5.5 cut the cost per run about 12x in the [model comparison](#model-comparison-2026-11-09) |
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

## What the tests cover

406 offline tests on 2026-11-30 (quoted as "400+"; the current count is in
[AGENTS.md §3](../AGENTS.md#3-status-snapshot)). They run on every pull request that touches code,
with no network, keys or model calls. Older copies of the README gave 241, the count in October
2026, before the provider seam, the eval harness and the reliability work were added.

| Area | Tests | What they pin |
|---|---:|---|
| Data tools and fallbacks | 126 | Each tool's output, its yfinance fallback, outages, the live suite's skip rule |
| Agent loop and write-up checks | 64 | Scripted fake model streams: tool choice, timeouts, turn limits, prose endings, invented citations, real bad write-ups |
| Scope guardrail and ticker resolution | 41 | What's in scope, and that resolving a ticker makes no network call unless needed |
| Caching and API-key safety | 37 | Cache lifetimes; keys never in URLs or errors |
| Eval harness | 32 | Replay isolation, scorers, case selection, cost arithmetic |
| API and streaming | 30 | Event order; a closed tab doesn't cancel the run |
| LLM vendor adapters | 28 | Fake OpenAI streams, timeouts, pricing, out-of-credits errors |
| Significance model | 25 | Bands, verdicts, the "what happened" paragraph |
| Snapshots, logging, usage log | 23 | Chart data, log format, what is stored |

Separately, 26 **live** tests check the outside world and are not in that count: 20 data-source
contracts that run every week (and open an issue on failure), and 6 that send each LLM vendor the
app's real request, which skip without keys.

Tests pin the *code's* behaviour. They say nothing about whether an answer is right, which is the
[limitation above](#the-main-limitation-no-causal-ground-truth).
