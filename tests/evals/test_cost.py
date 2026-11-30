"""evals/cost.py: the cold-cache marker, and the arithmetic behind docs/EVALUATION.md's cost table."""

from __future__ import annotations

import asyncio

import pytest
from volatility_explainer.llm.base import AssistantTurn, Usage
from volatility_explainer.llm.pricing import cost_usd

from evals.cost import MeteredProvider, bootstrap_ci, markdown, summarise, uncached_cost

TOOLS = [{"name": "a", "description": "first", "input_schema": {}},
         {"name": "b", "description": "last", "input_schema": {}}]


class RecordingProvider:
    name, model = "anthropic", "claude-haiku-5-5"

    def __init__(self):
        self.requests = []

    async def run_turn(self, *, system, history, tools, **kwargs):
        self.requests.append((system, tools))
        return AssistantTurn(tool_calls=[], usage=Usage(input_tokens=len(self.requests)))


def run_turns(cold: bool, turns: int = 2):
    inner = RecordingProvider()
    metered = MeteredProvider(inner, cold=cold)
    for _ in range(turns):
        asyncio.run(metered.run_turn(system="prompt", history=[], tools=TOOLS))
    return inner, metered


def test_cold_marker_leads_the_prompt_and_is_stable_within_a_run():
    inner, _ = run_turns(cold=True)
    (system1, tools1), (system2, tools2) = inner.requests
    # Same marker on both turns: turn 2 must still read what turn 1 cached, as in production.
    assert (system1, tools1) == (system2, tools2)
    # Both, because vendors order the prompt differently (Claude: tools, then system).
    assert system1.startswith("[run ") and tools1[0]["description"].startswith("[run ")
    assert tools1[-1] == TOOLS[-1]
    assert TOOLS[0]["description"] == "first"  # the shared definitions are untouched


def test_cold_markers_differ_between_runs():
    assert run_turns(cold=True)[0].requests[0] != run_turns(cold=True)[0].requests[0]


def test_warm_request_is_unchanged_and_usage_is_kept_per_turn():
    inner, metered = run_turns(cold=False)
    assert inner.requests[0] == ("prompt", TOOLS)
    assert [t["input_tokens"] for t in metered.turns] == [1, 2]


def record(cache="cold", status="complete", **tokens):
    usage = {"input_tokens": 1000, "cache_read_tokens": 4000, "cache_write_tokens": 2000,
             "output_tokens": 500, "turns": 2, "model": "claude-haiku-5-5", **tokens}
    spent = Usage(**{k: v for k, v in usage.items() if k.endswith("_tokens")})
    usage["cost_usd"] = cost_usd("claude-haiku-5-5", spent)
    return {"model": "m", "cache": cache, "status": status, "usage": usage}


def test_spend_by_token_class_adds_up_to_the_prorated_cost():
    row, = summarise([record(), record(output_tokens=900)])
    assert row["per_1000"] == pytest.approx(sum(row["spend"].values()))


def test_failed_run_still_counts_but_a_run_without_usage_does_not():
    row, = summarise([record(), record(status="incomplete"),
                      {"model": "m", "cache": "cold", "status": "error", "usage": None}])
    assert (row["runs"], row["completed"], row["no_usage"]) == (2, 1, 1)


def test_uncached_cost_bills_every_input_token_at_the_input_rate():
    usage = record()["usage"]
    assert uncached_cost("claude-haiku-5-5", usage) == pytest.approx((7000 * 0.10 + 500 * 0.50) / 1e6)


def test_bootstrap_interval_brackets_the_mean():
    low, high = bootstrap_ci([1.0, 2.0, 3.0, 4.0])
    assert low < 2.5 < high


def test_markdown_has_one_column_per_model_and_cache_state():
    text = markdown(summarise([record(), record(cache="warm")]), "x.jsonl")
    assert "`m`, cold cache | `m`, warm cache" in text
