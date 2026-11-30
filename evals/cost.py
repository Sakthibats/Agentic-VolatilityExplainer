"""Measure what an investigation costs per vendor, and prorate it to 1,000.

    python -m evals.cost run --models anthropic:claude-haiku-5-5,openai:gpt-6-luna@low \\
        --cases 30 --budget 0.30 --out evals/results/2026-11-30-cost.jsonl
    python -m evals.cost report evals/results/2026-11-30-cost.jsonl --write

evals.run compares answer quality; its cost column is flattered by the prompt cache, because
runs are back to back and each case repeats, so a vendor that caches whole prompts reads the
earlier repeats back. Here each case runs once per model under each cache state:

- cold: no earlier run's cache is reusable, what a visitor arriving after a quiet spell pays.
  A unique marker at the very start of the prompt (first tool description and system prompt)
  forces it. Turn 2 still reads what turn 1 wrote, as it does in production.
- warm: the system prompt and tools were cached by an earlier run, what steady traffic pays.

Token usage is kept per turn, so the report can say where the money goes.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import random
import statistics
import sys
import uuid
from pathlib import Path

from volatility_explainer.llm.base import LLMProvider, Usage
from volatility_explainer.llm.pricing import cost_usd, rates_for
from volatility_explainer.observability import configure_logging

from evals.cases import build_cases
from evals.replay import replay
from evals.run import parse_model, to_record

CACHE_STATES = ("cold", "warm")
# Usage field → its price key in llm/pricing.py. reasoning_tokens is part of output_tokens.
_PRICE_KEY = {"input_tokens": "input", "cache_read_tokens": "cache_read",
              "cache_write_tokens": "cache_write", "output_tokens": "output"}


class MeteredProvider:
    """Wraps a provider for ONE investigation: records each turn's usage and, when cold,
    prefixes the prompt with a marker no other run shares."""

    def __init__(self, inner: LLMProvider, *, cold: bool):
        self.inner, self.name, self.model = inner, inner.name, inner.model
        self.marker = f"[run {uuid.uuid4().hex}]\n" if cold else ""
        self.turns: list[dict] = []

    async def run_turn(self, *, system, history, tools, **kwargs):
        if self.marker:
            system = self.marker + system
            tools = [{**tools[0], "description": self.marker + tools[0]["description"]}, *tools[1:]]
        turn = await self.inner.run_turn(system=system, history=history, tools=tools, **kwargs)
        self.turns.append(dict(vars(turn.usage)))
        return turn

    def complete(self, prompt: str, *, max_tokens: int) -> str:
        return self.inner.complete(prompt, max_tokens=max_tokens)


async def run_async(args) -> int:
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"{out} exists; a cost batch is one uninterrupted run, pick a new --out")
    out.parent.mkdir(parents=True, exist_ok=True)
    labels = [m.strip() for m in args.models.split(",") if m.strip()]
    providers = {label: parse_model(label) for label in labels}
    cases = build_cases(args.cases, seed=args.seed)
    semaphore = asyncio.Semaphore(args.concurrency)
    state = {"spent": 0.0, "done": 0, "skipped": 0}

    async def run_one(case, label: str, cache: str) -> None:
        async with semaphore:
            if state["spent"] >= args.budget:
                state["skipped"] += 1
                return
            metered = MeteredProvider(providers[label], cold=cache == "cold")
            result = await replay(case.fixture(), case.query, metered)
            record = to_record(case, label, 0, result)
            record.update(cache=cache, turn_usage=metered.turns)
            with out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, default=str) + "\n")
            state["spent"] += (record["usage"] or {}).get("cost_usd") or 0.0
            state["done"] += 1
            print(f"[{state['done']}] {label:<30} {cache:<5} {case.id:<18} {record['status']:<10} "
                  f"total ${state['spent']:.4f}", file=sys.stderr)

    with out.with_suffix(".log").open("w", encoding="utf-8") as log, contextlib.redirect_stdout(log):
        configure_logging(stream=log, json_format=False)
        await asyncio.gather(*(run_one(c, m, "cold") for c in cases for m in labels))
        for label in labels:
            # Fill the prefix cache first, with a question no measured run asks, so it shares
            # the system prompt and tools but not a case's data.
            await replay(cases[0].fixture(), "what is moving this stock?", providers[label])
            await asyncio.gather(*(run_one(c, label, "warm") for c in cases))

    print(f"{state['done']} runs, {state['skipped']} skipped by the budget, "
          f"${state['spent']:.4f} (plus {len(labels)} unrecorded warm-up runs) → {out}", file=sys.stderr)
    return 0


def uncached_cost(model: str, usage: dict) -> float | None:
    """What the same tokens would cost with no prompt caching at all."""
    total_in = usage["input_tokens"] + usage["cache_read_tokens"] + usage["cache_write_tokens"]
    return cost_usd(model, Usage(input_tokens=total_in, output_tokens=usage["output_tokens"]))


def bootstrap_ci(values: list[float], n: int = 2000, seed: int = 7) -> tuple[float, float]:
    """95% interval for the mean, resampling runs."""
    rng = random.Random(seed)
    means = sorted(statistics.mean(rng.choices(values, k=len(values))) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n)]


def summarise(records: list[dict]) -> list[dict]:
    """One row per (model, cache state). A failed run still cost money, so every run with
    usage counts; runs with none (a provider error) are reported, not averaged in as zero."""
    rows = []
    for key in sorted({(r["model"], r["cache"]) for r in records}):
        group = [r for r in records if (r["model"], r["cache"]) == key]
        usages = [r["usage"] for r in group if r.get("usage")]
        if not usages:
            continue
        model_id = usages[0]["model"]
        rates = rates_for(model_id)
        tokens = {f: statistics.mean(u[f] for u in usages) for f in _PRICE_KEY}
        costs = [u["cost_usd"] for u in usages]
        low, high = bootstrap_ci(costs)
        rows.append({
            "model": key[0], "cache": key[1], "runs": len(usages), "no_usage": len(group) - len(usages),
            "completed": sum(r["status"] == "complete" for r in group),
            "turns": statistics.mean(u["turns"] for u in usages),
            "tokens": tokens,
            # dollars per 1,000 investigations, by token class
            "spend": {f: 1000 * tokens[f] * rates[k] / 1_000_000 for f, k in _PRICE_KEY.items()},
            "per_1000": 1000 * statistics.mean(costs), "ci": (1000 * low, 1000 * high),
            "max_run": max(costs), "total": sum(costs),
            "uncached_per_1000": 1000 * statistics.mean(uncached_cost(model_id, u) for u in usages),
        })
    return rows


_ROWS = [
    ("Runs with usage (completed)", lambda r: f"{r['runs']} ({r['completed']})"),
    ("Model turns per run", lambda r: f"{r['turns']:.2f}"),
    ("Uncached input tokens", lambda r: f"{r['tokens']['input_tokens']:,.0f}"),
    ("Cache-write tokens", lambda r: f"{r['tokens']['cache_write_tokens']:,.0f}"),
    ("Cache-read tokens", lambda r: f"{r['tokens']['cache_read_tokens']:,.0f}"),
    ("Output tokens", lambda r: f"{r['tokens']['output_tokens']:,.0f}"),
    ("$ per 1,000: uncached input", lambda r: f"${r['spend']['input_tokens']:.2f}"),
    ("$ per 1,000: cache writes", lambda r: f"${r['spend']['cache_write_tokens']:.2f}"),
    ("$ per 1,000: cache reads", lambda r: f"${r['spend']['cache_read_tokens']:.2f}"),
    ("$ per 1,000: output", lambda r: f"${r['spend']['output_tokens']:.2f}"),
    ("**$ per 1,000 investigations**", lambda r: f"**${r['per_1000']:.2f}**"),
    ("95% interval", lambda r: f"${r['ci'][0]:.2f} to ${r['ci'][1]:.2f}"),
    ("Dearest single run", lambda r: f"${r['max_run']:.5f}"),
    ("Same tokens without prompt caching, per 1,000", lambda r: f"${r['uncached_per_1000']:.2f}"),
]


def markdown(rows: list[dict], source: str) -> str:
    lines = [
        "| Mean per investigation | " + " | ".join(f"`{r['model']}`, {r['cache']} cache" for r in rows) + " |",
        "|---|" + "---:|" * len(rows),
    ]
    for label, cell in _ROWS:
        lines.append(f"| {label} | " + " | ".join(cell(r) for r in rows) + " |")
    lines += ["", f"Source: `{source}` · measured spend ${sum(r['total'] for r in rows):.4f}"]
    return "\n".join(lines)


def report(args) -> int:
    path = Path(args.results)
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    text = markdown(summarise(records), path.as_posix())
    print(text)
    if args.write:
        path.with_suffix(".md").write_text(text + "\n", encoding="utf-8")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("--models", required=True, help="comma-separated provider:model[@effort]")
    run.add_argument("--cases", type=int, default=30)
    run.add_argument("--concurrency", type=int, default=6)
    run.add_argument("--budget", type=float, default=0.30, help="stop starting runs past this, in USD")
    run.add_argument("--seed", type=int, default=7)
    run.add_argument("--out", required=True)
    rep = sub.add_parser("report")
    rep.add_argument("results")
    rep.add_argument("--write", action="store_true", help="also write <results>.md")
    args = parser.parse_args()
    return asyncio.run(run_async(args)) if args.command == "run" else report(args)


if __name__ == "__main__":
    sys.exit(main())
