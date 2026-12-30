"""The agent loop's contract, tested without assuming how the loop is built.

test_orchestrator.py pins behaviour through a fake Anthropic client. These tests drive
run_explainer only through its public seams (an LLMProvider, the tool table and the caches),
so they hold for any vendor, and for any other engine put behind the same function.

The centrepiece replays seeded random conversations: tools called twice, unknown tools, tools
that raise, prose replies, endings mixed with data calls. After each it checks what must
always be true, instead of one hand-written path at a time.
"""

from __future__ import annotations

import asyncio
import json
import random
import threading
import time
from types import SimpleNamespace

import pytest
from volatility_explainer.agent import orchestrator, tool_schemas
from volatility_explainer.api import service
from volatility_explainer.clients.redis_cache import TOOL_TTL_SECONDS
from volatility_explainer.llm.base import (
    AssistantTurn,
    OutOfCredits,
    ToolCall,
    ToolResults,
    Usage,
    UserMessage,
)

ANSWER = {
    "tiles": [{"agent": "price", "title": "Price", "summary": "Down 4%.", "reasoning": "Core."}],
    "hypotheses": [
        {"rank": 1, "hypothesis": "Guidance cut", "evidence": "Reuters", "confidence": "high", "caveat": "N/A"},
        {"rank": 2, "hypothesis": "Sector selloff", "evidence": "Limited", "confidence": "low", "caveat": "N/A"},
    ],
    "explanation": "A guidance cut is the most likely cause.",
}
DATA_TOOLS = [
    t["name"] for t in tool_schemas.TOOL_DEFINITIONS if t["name"] not in tool_schemas.TERMINAL_TOOLS
]


# ── Fakes ────────────────────────────────────────────────────────────────────


class ScriptedProvider:
    """Plays back one scripted turn per call and records the history it was sent.

    A turn is a list of (tool name, input) pairs, or an exception to raise.
    """

    name = "anthropic"
    model = "scripted"

    def __init__(self, *turns):
        self._turns = list(turns)
        self.histories: list[list] = []

    async def run_turn(self, *, history, stream_tool=None, on_tool_input=None, **_kwargs):
        self.histories.append(list(history))
        number = len(self.histories)
        turn = self._turns[number - 1]
        await asyncio.sleep(0)  # a real turn always yields to the event loop
        if isinstance(turn, Exception):
            raise turn
        calls = [
            ToolCall(id=f"call_{number}_{i}", name=name, input=tool_input)
            for i, (name, tool_input) in enumerate(turn)
        ]
        for call in calls:
            if on_tool_input is not None and call.name == stream_tool:
                payload = json.dumps(call.input)
                for end in range(1, len(payload) + 1):
                    on_tool_input(call.name, payload[:end])
        return AssistantTurn(
            tool_calls=calls, text="" if calls else "prose",
            usage=Usage(input_tokens=10, cache_read_tokens=3, output_tokens=5),
        )


def submit(**changes):
    return ("submit_analysis", {**ANSWER, **changes})


def call(name, ticker="AAPL"):
    return (name, {} if name == "get_macro" else {"ticker": ticker})


@pytest.fixture
def tools(monkeypatch):
    """Every data tool stubbed, Redis off. `fetched` records (tool, ticker) in fetch order;
    set `behaviour[name]` to a function of the ticker to change what a tool does."""
    state = SimpleNamespace(fetched=[], behaviour={})
    lock = threading.Lock()

    def stub(name):
        def fetch(inputs):
            ticker = inputs.get("ticker")
            with lock:
                state.fetched.append((name, ticker))
            if name in state.behaviour:
                return state.behaviour[name](ticker)
            return {"tool": name, "ticker": ticker}
        return fetch

    for name in DATA_TOOLS:
        monkeypatch.setitem(orchestrator._TOOL_DISPATCH, name, stub(name))
    monkeypatch.setattr(orchestrator, "get_cached_tool_data", lambda ticker, names: {})
    monkeypatch.setattr(orchestrator, "set_cached_tool_data", lambda ticker, data: None)
    return state


async def analyze(monkeypatch, provider, *, question="why?"):
    """The run as the API sees it: orchestrator plus result shaping. Returns the result and
    whatever was written to the final-answer cache."""
    stored: list[dict] = []
    decision = SimpleNamespace(in_scope=True, ticker="AAPL", question=question, message="")
    monkeypatch.setattr(service, "evaluate_query", lambda _q: decision)
    monkeypatch.setattr(service, "is_configured", lambda *_: True)
    monkeypatch.setattr(service, "get_provider", lambda *_: provider)
    monkeypatch.setattr(service, "get_cached_final_answer", lambda *_: None)
    monkeypatch.setattr(service, "set_cached_final_answer", lambda _t, _v, r: stored.append(r))
    monkeypatch.setattr(service, "log_query_background", lambda **_: None)
    already_running = set(threading.enumerate())
    result = await service.analyze("AAPL", "session")
    for thread in set(threading.enumerate()) - already_running:
        if thread.daemon:  # the cache write-back; the thread pool's workers aren't daemons
            thread.join(timeout=5)
    return result, stored


# ── What must hold for every conversation ────────────────────────────────────


def _random_script(rng: random.Random) -> list[list]:
    """Up to 7 turns of whatever a model might do, sensible or not."""
    turns = []
    for _ in range(orchestrator._MAX_TURNS):
        kind = rng.random()
        if kind < 0.08:
            turns.append([])  # prose, no tool call
            continue
        names = rng.choices([*DATA_TOOLS, "not_a_tool"], k=rng.randint(1, 4))
        turn = [call(name) for name in names]
        if kind < 0.35:
            ending = submit() if rng.random() < 0.8 else ("flag_out_of_scope", {})
            turn = [ending] if rng.random() < 0.6 else [*turn, ending]
            rng.shuffle(turn)
        turns.append(turn)
    return turns


def _expected_ending(script: list[list]) -> tuple[int, str]:
    """(turns used, status), read straight off the script."""
    for number, turn in enumerate(script, start=1):
        if not turn:
            return number, "incomplete"
        for name, _ in turn:
            if name in tool_schemas.TERMINAL_TOOLS:
                return number, "complete" if name == "submit_analysis" else "guardrail"
    return len(script), "incomplete"


def _assert_well_formed(history: list) -> None:
    """Both vendors reject a conversation that breaks this: one user message, then tool-call
    turns each answered once per call, in order, with valid JSON."""
    assert isinstance(history[0], UserMessage)
    rest = history[1:]
    assert len(rest) % 2 == 0
    for turn, results in zip(rest[::2], rest[1::2], strict=True):
        assert isinstance(turn, AssistantTurn) and turn.tool_calls
        assert isinstance(results, ToolResults)
        assert [call_id for call_id, _ in results.results] == [c.id for c in turn.tool_calls]
        for _, content in results.results:
            assert isinstance(json.loads(content), dict)


@pytest.mark.parametrize("seed", range(60))
async def test_any_conversation_ends_in_bounds_with_a_well_formed_history(tools, seed):
    rng = random.Random(seed)
    script = _random_script(rng)

    def explode(_ticker):
        raise RuntimeError("upstream down")

    for name in rng.sample(DATA_TOOLS, k=2):
        tools.behaviour[name] = explode
    provider = ScriptedProvider(*script)

    result = await orchestrator.run_explainer("AAPL", provider=provider)

    turns, status = _expected_ending(script)
    assert (len(provider.histories), result["status"]) == (turns, status)

    for history in provider.histories:
        _assert_well_formed(history)
    # Append-only: rewriting an earlier item would invalidate the vendor's prompt cache.
    for earlier, later in zip(provider.histories, provider.histories[1:], strict=False):
        assert later[: len(earlier)] == earlier

    # Every tool the model asked for before the ending has a result; nothing else was fetched.
    asked = {name for turn in script[:turns - 1] for name, _ in turn}
    if status == "incomplete" and script[turns - 1]:  # out of turns: the last round still ran
        asked |= {name for name, _ in script[turns - 1]}
    assert set(result["data"]) == asked | set(orchestrator._PREFETCH_TOOLS)

    usage = result["usage"]
    assert usage["turns"] == turns
    assert (usage["input_tokens"], usage["cache_read_tokens"], usage["output_tokens"]) == (
        10 * turns, 3 * turns, 5 * turns
    )


@pytest.mark.parametrize("ending", ["submit_analysis", "flag_out_of_scope"])
async def test_an_ending_beats_data_calls_made_in_the_same_turn(tools, ending):
    # The answer is already written, so fetching for it would be paid for and never read.
    final = submit() if ending == "submit_analysis" else (ending, {})
    provider = ScriptedProvider([call("get_news"), final, call("get_macro")])

    result = await orchestrator.run_explainer("AAPL", provider=provider)

    assert result["status"] == ("complete" if ending == "submit_analysis" else "guardrail")
    assert {name for name, _ in tools.fetched} == set(orchestrator._PREFETCH_TOOLS)


async def test_a_repeated_tool_is_answered_from_the_first_result(tools):
    counter = iter(range(100))
    tools.behaviour["get_news"] = lambda _t: {"fetch": next(counter)}
    provider = ScriptedProvider([call("get_news")], [call("get_news"), call("get_macro")], [submit()])

    await orchestrator.run_explainer("AAPL", provider=provider)

    first, second = (h.results for h in provider.histories[-1][-3::2])
    assert first[0][1] == second[0][1] == '{"fetch": 0}'
    assert json.loads(second[1][1])["tool"] == "get_macro"


async def test_every_data_source_failing_still_ends_in_an_answer(tools):
    def explode(_ticker):
        raise ConnectionError("no network")

    tools.behaviour = dict.fromkeys(DATA_TOOLS, explode)
    overviews: list[str] = []
    provider = ScriptedProvider([call(name) for name in DATA_TOOLS], [submit()])

    result = await orchestrator.run_explainer("AAPL", provider=provider, on_overview=overviews.append)

    assert result["status"] == "complete"
    assert result["overview"] == "" and overviews == []
    assert all(data == {"error": "no network"} for data in result["data"].values())


async def test_concurrent_runs_never_see_each_others_data(tools):
    tickers = ["AAPL", "MSFT", "TSLA", "NVDA"]
    providers = [
        ScriptedProvider([call("get_news", t)], [call("get_analyst_sentiment", t)], [submit()])
        for t in tickers
    ]

    results = await asyncio.gather(*(
        orchestrator.run_explainer(t, provider=p) for t, p in zip(tickers, providers, strict=True)
    ))

    for ticker, result in zip(tickers, results, strict=True):
        assert result["ticker"] == ticker
        assert {data["ticker"] for data in result["data"].values()} == {ticker}


# ── Failures inside a turn ───────────────────────────────────────────────────


async def test_a_model_failure_mid_run_becomes_an_error_result_and_is_not_cached(tools, monkeypatch):
    provider = ScriptedProvider([call("get_news")], RuntimeError("req_123 overloaded"))

    result, stored = await analyze(monkeypatch, provider, question="")

    assert result.status == "error"
    assert "req_123" not in result.error_message
    assert stored == []


async def test_running_out_of_credits_mid_run_reaches_the_reader_as_switch_model(tools, monkeypatch):
    result, _ = await analyze(monkeypatch, ScriptedProvider([call("get_news")], OutOfCredits("anthropic")))

    assert result.status == "error"
    assert "Switch to OpenAI" in result.error_message


@pytest.mark.parametrize("script", [[[]], [[("flag_out_of_scope", {})]]], ids=["prose", "refusal"])
async def test_only_a_complete_answer_is_cached_for_the_next_reader(tools, monkeypatch, script):
    result, stored = await analyze(monkeypatch, ScriptedProvider(*script), question="")

    assert result.status in ("incomplete", "guardrail")
    assert stored == []


async def test_a_complete_answer_to_a_bare_ticker_is_cached_and_to_a_question_is_not(tools, monkeypatch):
    _, stored = await analyze(monkeypatch, ScriptedProvider([submit()]), question="")
    assert [r["summary"] for r in stored] == [ANSWER["explanation"]]

    _, stored = await analyze(monkeypatch, ScriptedProvider([submit()]), question="is it overvalued?")
    assert stored == []


# ── Answers that break the schema ────────────────────────────────────────────

# Claude doesn't validate tool input it streams, so any of these can arrive.
BROKEN = [
    {"tiles": None}, {"tiles": "none"}, {"tiles": [None, "x", {}]},
    {"hypotheses": None}, {"hypotheses": [{"rank": "first"}]},
    {"hypotheses": [{"hypothesis": "Guidance cut", "rank": "first", "confidence": "certain"}]},
    {"explanation": None}, {"explanation": 5},
    {"tiles": [{"agent": "price", "title": None, "summary": "Down 4%."}]},
    {"tiles": [{"agent": "price", "title": "Price", "summary": {"text": "Down 4%."}}]},
    {"hypotheses": [{"hypothesis": "Guidance cut", "evidence": 4.1}]},
    {"hypotheses": [{"hypothesis": "Guidance cut", "evidence": "x", "caveat": None}]},
]


async def test_wrong_typed_fields_are_repaired_and_reported(tools):
    provider = ScriptedProvider([submit(
        tiles=[
            {"agent": "price", "title": None, "summary": "Down 4%."},
            {"agent": "news", "title": "News", "summary": {"text": "no honest rendering"}},
        ],
        hypotheses=[{"rank": 1, "hypothesis": "Guidance cut", "evidence": 4.1, "confidence": "high"}],
    )])

    result = await orchestrator.run_explainer("AAPL", provider=provider)

    assert result["tiles"] == [{"agent": "price", "title": "", "summary": "Down 4%."}]
    assert result["hypotheses"] == [
        {"rank": 1, "hypothesis": "Guidance cut", "evidence": "4.1", "confidence": "high"}
    ]
    assert result["answer_repairs"] == ["malformed_tile_dropped", "wrong_typed_field"]


async def test_a_link_the_model_puts_on_a_tile_never_reaches_the_reader(tools, monkeypatch):
    tile = {**ANSWER["tiles"][0], "citations": [{"number": 1, "source": "x", "url": "https://made.up"}]}

    result, _ = await analyze(monkeypatch, ScriptedProvider([submit(tiles=[tile])]))

    assert "made.up" not in result.model_dump_json()


@pytest.mark.parametrize("broken", BROKEN, ids=lambda b: json.dumps(b)[:60])
async def test_a_malformed_field_never_costs_the_reader_the_run(tools, monkeypatch, broken):
    result, _ = await analyze(monkeypatch, ScriptedProvider([submit(**broken)]))

    assert result.status != "error"
    result.model_dump_json()


async def test_an_answer_without_an_explanation_is_not_complete_or_cached(tools, monkeypatch):
    # What the Anthropic SDK returns when max_tokens cuts submit_analysis off: the fields
    # finished so far. The explanation is written last, so it is the one that goes missing.
    # (The OpenAI adapter drops a cut-off call, so there the run is already "incomplete".)
    cut_off = ("submit_analysis", {"tiles": ANSWER["tiles"]})

    result, stored = await analyze(monkeypatch, ScriptedProvider([cut_off]), question="")

    assert (result.status, stored) == ("incomplete", [])


# ── What goes into the caches ────────────────────────────────────────────────


async def test_a_call_for_another_ticker_never_poisons_this_tickers_cache(tools):
    # "Why did AAPL drop when MSFT didn't?" invites exactly this call.
    provider = ScriptedProvider([call("get_news", "MSFT")], [submit()])
    await orchestrator.run_explainer("AAPL", provider=provider)

    provider = ScriptedProvider([call("get_news", "AAPL")], [submit()])
    result = await orchestrator.run_explainer("AAPL", provider=provider)

    assert result["data"]["get_news"]["ticker"] == "AAPL"


@pytest.mark.parametrize("same_turn", [True, False])
async def test_a_refused_ticker_never_stands_in_for_the_real_result(tools, same_turn):
    other, own = call("get_news", "MSFT"), call("get_news", "AAPL")
    script = [[own, other], [submit()]] if same_turn else [[other], [own], [submit()]]
    provider = ScriptedProvider(*script)

    result = await orchestrator.run_explainer("AAPL", provider=provider)

    assert result["data"]["get_news"]["ticker"] == "AAPL"
    assert ("get_news", "MSFT") not in tools.fetched
    answers = [
        json.loads(content)
        for item in provider.histories[-1][3:] if isinstance(item, ToolResults)
        for _, content in item.results
    ]
    [refusal] = [a["error"] for a in answers if "error" in a]
    assert "AAPL only" in refusal and "MSFT" in refusal


@pytest.mark.parametrize("tool_input", [
    {"ticker": "BRK.B"}, {"ticker": " $brk-b "}, {"ticker": ""}, {"ticker": None}, {},
], ids=str)
async def test_the_runs_ticker_is_fetched_however_the_model_spells_it(tools, tool_input):
    provider = ScriptedProvider([("get_news", tool_input)], [submit()])

    result = await orchestrator.run_explainer("BRK-B", provider=provider)

    assert result["data"]["get_news"]["ticker"] == "BRK-B"


@pytest.mark.parametrize(("name", "failure"), [
    ("get_events", {"earnings_status": "unavailable", "events": [{"type": "fomc"}]}),
    ("get_analyst_sentiment", {"analyst_coverage": "unavailable"}),
])
async def test_an_unavailable_source_is_shown_to_the_model_but_not_cached(tools, name, failure):
    tools.behaviour[name] = lambda _t: failure
    first = await orchestrator.run_explainer("AAPL", provider=ScriptedProvider([call(name)], [submit()]))
    del tools.behaviour[name]
    second = await orchestrator.run_explainer("AAPL", provider=ScriptedProvider([call(name)], [submit()]))

    assert first["data"][name] == failure
    assert second["data"][name]["tool"] == name


def test_an_etf_without_analysts_or_earnings_is_an_answer_not_a_failure():
    assert not orchestrator._is_failed_fetch({"analyst_coverage": "none"})
    assert not orchestrator._is_failed_fetch({"earnings_status": "none"})


@pytest.mark.parametrize("name", DATA_TOOLS)
def test_no_real_tool_gets_a_total_outage_cached(monkeypatch, name):
    # The real fetchers with every upstream down: whatever shape each one reports that in
    # has to be recognised, or the failure is served for hours.
    def down(*_args, **_kwargs):
        raise ConnectionError("upstream down")

    class DeadTicker:  # like yfinance's, it fails when read, not when created
        def __init__(self, _symbol): ...
        __getattr__ = down

    cached: list[str] = []
    monkeypatch.setattr("yfinance.Ticker", DeadTicker)
    monkeypatch.setattr("httpx.Client.request", down)
    monkeypatch.setattr("time.sleep", lambda _s: None)  # the retry backoff
    monkeypatch.setattr(orchestrator, "get_cached_tool_data", lambda _t, _names: {})
    monkeypatch.setattr(orchestrator, "set_cached_tool_data", lambda _t, data: cached.extend(data))

    result, _ = orchestrator._execute_tool(name, {}, "AAPL")

    assert orchestrator._is_failed_fetch(result)
    assert cached == []


async def test_a_failed_fetch_is_tried_again_on_the_next_run(tools):
    # The tools report an upstream failure as {"error": ...} rather than raising, and
    # get_news is cached for 4 hours: one blip hides the news from every reader until then.
    tools.behaviour["get_news"] = lambda t: {"ticker": t, "headlines": [], "error": "503"}
    await orchestrator.run_explainer("AAPL", provider=ScriptedProvider([call("get_news")], [submit()]))

    tools.behaviour["get_news"] = lambda t: {"ticker": t, "headlines": []}
    result = await orchestrator.run_explainer(
        "AAPL", provider=ScriptedProvider([call("get_news")], [submit()])
    )

    assert "error" not in result["data"]["get_news"]


async def test_a_tool_that_raises_is_tried_again_on_the_next_run(tools):
    def explode(_ticker):
        raise RuntimeError("boom")

    tools.behaviour["get_news"] = explode
    await orchestrator.run_explainer("AAPL", provider=ScriptedProvider([call("get_news")], [submit()]))
    del tools.behaviour["get_news"]
    result = await orchestrator.run_explainer(
        "AAPL", provider=ScriptedProvider([call("get_news")], [submit()])
    )

    assert "error" not in result["data"]["get_news"]


# ── What a run reports about itself ──────────────────────────────────────────


async def test_only_tools_really_served_from_a_cache_are_reported_as_cached(tools, monkeypatch):
    def explode(_ticker):
        raise RuntimeError("boom")

    tools.behaviour["get_macro"] = explode
    monkeypatch.setattr(orchestrator, "get_cached_tool_data",
                        lambda _t, names: {n: {"cached": True} for n in names if n == "get_news"})
    provider = ScriptedProvider(
        [call("get_news"), call("get_macro"), call("get_options_data"), call("not_a_tool")], [submit()]
    )

    result = await orchestrator.run_explainer("AAPL", provider=provider)

    assert result["cache_hits"] == ["get_news"]
    assert result["data"]["get_news"] == {"cached": True}


async def test_run_times_are_reported_in_milliseconds(tools):
    def slow(_ticker):
        time.sleep(0.05)
        return {}

    tools.behaviour["get_events"] = slow  # in the prefetch
    tools.behaviour["get_news"] = slow  # chosen by the model
    provider = ScriptedProvider([call("get_news")], [submit()])

    usage = (await orchestrator.run_explainer("AAPL", provider=provider))["usage"]

    assert 100 <= usage["tool_ms"] <= usage["total_ms"] < 5000
    assert 0 <= usage["llm_ms"] < 5000


async def test_repairs_are_reported_only_for_a_submitted_answer(tools, caplog):
    too_many = submit(tiles=ANSWER["tiles"] * 5)
    with caplog.at_level("INFO"):
        clean = await orchestrator.run_explainer("AAPL", provider=ScriptedProvider([submit()]))
        assert "[answer]" not in caplog.text  # the Cloud Logging search string
        repaired = await orchestrator.run_explainer("AAPL", provider=ScriptedProvider([too_many]))

    assert clean["answer_repairs"] == []
    assert repaired["answer_repairs"] == ["too_many_tiles"]
    assert "[answer]  AAPL   repaired: too_many_tiles" in caplog.text


# ── Citations ────────────────────────────────────────────────────────────────


async def test_invented_citations_are_removed_and_the_first_news_tile_gets_three_links(tools):
    headlines = [{"headline": f"h{i}", "source": "Reuters", "url": f"https://r.example/{i}"} for i in range(1, 6)]
    tools.behaviour["get_news"] = lambda _t: {"headlines": headlines}
    news_tile = {"agent": "news", "title": "News", "summary": "A cut.", "reasoning": "Cause."}
    provider = ScriptedProvider([call("get_news")], [submit(
        tiles=[dict(news_tile), dict(news_tile)], explanation="A cut [5]. Also [9] and [0]. Again [5]."
    )])

    result = await orchestrator.run_explainer("AAPL", provider=provider)

    assert result["summary"] == "A cut [5]. Also and. Again [5]."
    assert result["citations"] == [{"number": 5, "source": "Reuters", "url": "https://r.example/5"}]
    assert "invalid_citation" in result["quality_flags"]
    assert [[c["number"] for c in t.get("citations", [])] for t in result["tiles"]] == [[1, 2, 3], []]


# ── Streaming the explanation ────────────────────────────────────────────────

EXPLANATIONS = [
    "Plain text.",
    'He said "sell", then C:\\temp\\ and a new\nline\tand tab.',
    "Zürich — 日本 ▲ 4%",
    '"explanation": "a decoy key inside the value"',
    "ends with a backslash \\",
    "Up 🚀 today 📈",  # each is written as two \\u escapes, and half of one can't be encoded
]


@pytest.mark.parametrize("ascii_only", [True, False], ids=["escaped", "utf8"])
@pytest.mark.parametrize("text", EXPLANATIONS)
def test_every_prefix_of_the_stream_reads_as_a_prefix_of_the_text(text, ascii_only):
    # Chunk boundaries are the vendor's choice, so a cut at any character must be safe.
    decoy = [{"agent": "price", "summary": 'says "explanation": "not this"'}]
    payload = json.dumps({"tiles": decoy, "explanation": text}, ensure_ascii=ascii_only)

    seen = [
        orchestrator._partial_json_string(payload[:end], "explanation")
        for end in range(len(payload) + 1)
    ]

    shown = [s for s in seen if s is not None]
    assert all(text.startswith(s) for s in shown)
    "".join(shown).encode("utf-8")  # raises on half an emoji
    assert [len(s) for s in shown] == sorted(len(s) for s in shown)
    assert shown[-1] == text


# ── Wiring ───────────────────────────────────────────────────────────────────


def test_every_tool_the_model_sees_is_wired_up_everywhere():
    # Four hand-kept lists. A miss is silent: an "Unknown tool" result, a raw label on
    # screen, or a default TTL.
    names = set(DATA_TOOLS)
    assert set(orchestrator._TOOL_DISPATCH) == names
    assert set(orchestrator._STEP_LABELS) == names
    assert set(TOOL_TTL_SECONDS) == names
    assert set(orchestrator._PREFETCH_TOOLS) <= names
