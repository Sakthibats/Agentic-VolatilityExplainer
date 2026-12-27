"""The usage-log payload, and what the background worker does with it. Never a real write:
the Supabase client is a fake, and the fallback file lives in tmp_path."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
from volatility_explainer.analytics import supabase_logger


def _logged(monkeypatch, result: dict) -> dict:
    queued: list[dict] = []
    monkeypatch.setattr(supabase_logger, "_ensure_worker", lambda: None)
    monkeypatch.setattr(supabase_logger._queue, "put_nowait", queued.append)
    supabase_logger.log_query_background(
        anonymous_id="anon", ticker="AAPL", query="", result=result, elapsed_ms=12.3,
    )
    return queued[0]


def test_quality_flags_are_logged_for_a_checked_explanation(monkeypatch):
    payload = _logged(monkeypatch, {"summary": "Why.", "quality_flags": ["too_long"]})
    assert payload["quality_flags"] == ["too_long"]


def test_a_clean_explanation_logs_an_empty_list_not_null(monkeypatch):
    """[] (checked, clean) and None (nothing checked) must stay distinguishable in SQL."""
    payload = _logged(monkeypatch, {"summary": "Why.", "quality_flags": []})
    assert payload["quality_flags"] == []


def test_no_explanation_logs_null_flags(monkeypatch):
    assert _logged(monkeypatch, {"status": "error", "data": {}})["quality_flags"] is None
    assert _logged(monkeypatch, {"summary": "", "quality_flags": []})["quality_flags"] is None


def test_the_model_that_answered_is_logged(monkeypatch):
    queued: list[dict] = []
    monkeypatch.setattr(supabase_logger, "_ensure_worker", lambda: None)
    monkeypatch.setattr(supabase_logger._queue, "put_nowait", queued.append)
    supabase_logger.log_query_background(
        anonymous_id="anon", ticker="AAPL", query="", result={"summary": "Why."},
        elapsed_ms=1.0, llm_provider="openai", llm_model="gpt-6-luna",
    )

    assert (queued[0]["llm_provider"], queued[0]["llm_model"]) == ("openai", "gpt-6-luna")


def test_fallback_log_is_not_written_inside_the_installed_package():
    # Installed in the Docker image the package sits in site-packages, which the non-root
    # user can't write to; the fallback lives under the working directory (/app/data there).
    package_dir = Path(supabase_logger.__file__).resolve().parents[1]
    assert package_dir not in supabase_logger._FALLBACK_LOG_PATH.resolve().parents
    assert supabase_logger._FALLBACK_LOG_PATH.parent.name == "data"


QUERY = "why did my AAPL position tank"
SESSION = "3f6c1d1e-session-id"
ROW = {"anonymous_id": SESSION, "ticker": "AAPL", "query": QUERY, "status": "complete"}


class _FakeSupabase:
    """client.table(name).insert(row).execute(), failing while `down` is set."""

    def __init__(self, *, down: bool):
        self.down = down
        self.inserted: list[dict] = []

    def table(self, _name):
        return self

    def insert(self, row):
        self._row = row
        return self

    def execute(self):
        if self.down:
            raise ConnectionError("supabase unreachable")
        self.inserted.append(self._row)


@pytest.fixture
def worker(monkeypatch, tmp_path):
    """The worker's dependencies, faked: configured credentials, a fake client, no retry
    sleeps, and the fallback file in tmp_path. Returns a function to set the client."""
    monkeypatch.setattr(supabase_logger, "_FALLBACK_LOG_PATH", tmp_path / "data" / "failed.jsonl")
    monkeypatch.setattr(supabase_logger, "_RETRY_DELAY_SECONDS", 0)
    monkeypatch.setattr(supabase_logger, "_creds", lambda: ("https://x.supabase.co", "key"))

    def use(client):
        monkeypatch.setattr(supabase_logger, "_get_client", lambda url, key: client)
        return client

    return use


def _kept_locally() -> list[dict]:
    path = supabase_logger._FALLBACK_LOG_PATH
    return [json.loads(line)["payload"] for line in path.read_text().splitlines()] if path.exists() else []


def test_a_failed_write_keeps_the_row_locally_and_logs_no_query_or_session(worker, caplog):
    # PRIVACY.md: the query text and session ID reach Supabase only, never a log line.
    worker(_FakeSupabase(down=True))

    with caplog.at_level(logging.ERROR, logger=supabase_logger.__name__):
        supabase_logger._process(ROW)

    assert _kept_locally() == [ROW]
    assert "write failed after 3 attempt(s)" in caplog.text
    assert "ticker=AAPL" in caplog.text
    assert QUERY not in caplog.text and SESSION not in caplog.text


def test_rows_kept_locally_are_replayed_on_the_next_successful_write(worker):
    worker(_FakeSupabase(down=True))
    supabase_logger._process(ROW)
    client = worker(_FakeSupabase(down=False))

    later = {**ROW, "ticker": "MSFT"}
    supabase_logger._process(later)

    assert client.inserted == [ROW, later]  # the earlier failure first
    assert not supabase_logger._FALLBACK_LOG_PATH.exists()


def test_an_unreachable_supabase_keeps_the_row_locally(worker):
    worker(None)  # client construction failed and is cooling down
    supabase_logger._process(ROW)
    assert _kept_locally() == [ROW]


def test_without_credentials_nothing_is_written_anywhere(worker, monkeypatch):
    client = worker(_FakeSupabase(down=False))
    monkeypatch.setattr(supabase_logger, "_creds", lambda: None)

    supabase_logger._process(ROW)

    assert client.inserted == []
    assert _kept_locally() == []


def test_the_visitors_country_is_logged(monkeypatch):
    queued: list[dict] = []
    monkeypatch.setattr(supabase_logger, "_ensure_worker", lambda: None)
    monkeypatch.setattr(supabase_logger._queue, "put_nowait", queued.append)
    supabase_logger.log_query_background(
        anonymous_id="anon", ticker="AAPL", query="", result={}, elapsed_ms=1.0, country="SG",
    )

    assert queued[0]["country"] == "SG"
