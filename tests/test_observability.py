"""observability.py: the log line format, the config, and the keys-out-of-logs guard."""

from __future__ import annotations

import asyncio
import io
import json
import logging

import httpx
import pytest
from volatility_explainer import observability
from volatility_explainer.clients.fred import FredClient
from volatility_explainer.observability import JsonFormatter, bind_run_id, configure_logging


@pytest.fixture(autouse=True)
def _restore_root_logger():
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    token = observability._run_id.set(None)
    yield
    root.handlers[:] = handlers
    root.setLevel(level)
    observability._run_id.reset(token)


def _record(message: str, level: int = logging.INFO, **extra) -> logging.LogRecord:
    record = logging.LogRecord("volatility_explainer.x", level, __file__, 1, message, None, None)
    for key, value in extra.items():
        setattr(record, key, value)
    return record


def test_a_json_line_is_one_cloud_logging_entry_with_its_fields():
    line = json.loads(JsonFormatter().format(_record("[run:AAPL] complete", fields={"cost_usd": 0.0014})))
    assert line == {
        "severity": "INFO", "message": "[run:AAPL] complete",
        "logger": "volatility_explainer.x", "cost_usd": 0.0014,
    }


def test_fields_cannot_overwrite_severity_or_message():
    line = json.loads(JsonFormatter().format(
        _record("real", logging.ERROR, fields={"severity": "INFO", "message": "fake"})
    ))
    assert (line["severity"], line["message"]) == ("ERROR", "real")


def test_every_line_in_a_run_carries_its_run_id_even_on_worker_threads():
    async def run() -> tuple[str, dict]:
        run_id = bind_run_id()
        line = await asyncio.to_thread(lambda: JsonFormatter().format(_record("tool")))
        return run_id, json.loads(line)

    run_id, line = asyncio.run(run())
    assert line["run_id"] == run_id


def test_an_exception_is_kept_in_the_message():
    try:
        raise RuntimeError("upstream down")
    except RuntimeError:
        import sys

        record = _record("failed", logging.ERROR, exc_info=sys.exc_info())
    message = json.loads(JsonFormatter().format(record))["message"]
    assert message.startswith("failed\nTraceback") and "upstream down" in message


@pytest.mark.parametrize(("env", "expect_json"), [
    ({}, False),
    ({"K_SERVICE": "volx-api"}, True),               # Cloud Run sets K_SERVICE
    ({"K_SERVICE": "volx-api", "LOG_FORMAT": "text"}, False),
    ({"LOG_FORMAT": "json"}, True),
])
def test_format_is_json_on_cloud_run_and_text_elsewhere(monkeypatch, env, expect_json):
    for key in ("K_SERVICE", "LOG_FORMAT"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    out = io.StringIO()
    configure_logging(stream=out)
    logging.getLogger("volatility_explainer.test").info("hello")
    text = out.getvalue().strip()
    assert text.startswith("{") is expect_json
    assert "hello" in text


def test_configuring_twice_leaves_one_handler_and_keeps_other_handlers():
    other = logging.NullHandler()
    logging.getLogger().addHandler(other)
    configure_logging(stream=io.StringIO())
    configure_logging(stream=io.StringIO())
    ours = [h for h in logging.getLogger().handlers if getattr(h, observability._HANDLER_MARK, False)]
    assert len(ours) == 1
    assert other in logging.getLogger().handlers


def test_a_fred_api_key_never_reaches_the_log_even_at_debug():
    # httpx logs each request URL at INFO, and FRED takes its key in the query string.
    out = io.StringIO()
    configure_logging(stream=out, json_format=True, level="DEBUG")
    settings = type("S", (), {"fred_api_key": type("K", (), {"get_secret_value": lambda self: "FREDSECRET"})()})()
    client = httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={"observations": []})
    ))
    FredClient(settings, client=client).get_series_observations("VIXCLS", limit=1)
    assert "FREDSECRET" not in out.getvalue()


def _settings_with(monkeypatch, **values):
    """Real Settings as get_settings() returns them to the log redactor. Every secret not
    given is blank, so neither .env nor an exported variable on this machine changes the test."""
    from pydantic import SecretStr
    from volatility_explainer import config

    blank = {
        name: "" for name, field in config.Settings.model_fields.items()
        if field.annotation is SecretStr
    }
    settings = config.Settings(_env_file=None, **{**blank, **values})
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    return settings


@pytest.mark.parametrize("json_format", [True, False])
def test_a_configured_secret_is_redacted_from_the_message_and_the_traceback(monkeypatch, json_format):
    # The safety net behind the per-client guards: a future line that prints a key anyway.
    _settings_with(monkeypatch, anthropic_api_key="sk-ant-LEAKME123456", supabase_key="eyJsupaLEAKME789")
    out = io.StringIO()
    configure_logging(stream=out, json_format=json_format)

    try:
        raise RuntimeError("401 for key sk-ant-LEAKME123456")
    except RuntimeError:
        logging.getLogger("volatility_explainer.x").exception("header was %s", "eyJsupaLEAKME789")

    text = out.getvalue()
    assert "LEAKME" not in text
    assert text.count(observability.REDACTED) >= 3  # message, exception line, traceback
    assert "401 for key" in text  # the rest of the line survives


def test_only_the_password_inside_a_redis_url_is_redacted(monkeypatch):
    _settings_with(monkeypatch, redis_url="redis://default:p%40ss-REDISPW9@cache.example:6379")
    out = io.StringIO()
    configure_logging(stream=out, json_format=True)

    logging.getLogger("volatility_explainer.x").error(
        "Error connecting to cache.example:6379 with p%40ss-REDISPW9 / p@ss-REDISPW9"
    )

    message = json.loads(out.getvalue())["message"]
    assert "REDISPW9" not in message  # both the URL-encoded and the decoded spelling
    assert "cache.example:6379" in message  # the host is not a secret: it stays debuggable


def test_unset_or_short_settings_redact_nothing(monkeypatch):
    # An empty key must not turn every "" into [REDACTED]; a short value would blank words.
    _settings_with(monkeypatch, fred_api_key="", finnhub_api_key="abc")
    assert observability.configured_secrets() == []
    out = io.StringIO()
    configure_logging(stream=out, json_format=False)
    logging.getLogger("volatility_explainer.x").info("abc and more")
    assert out.getvalue().strip() == "abc and more"


def test_the_openai_sdks_http_fork_does_not_log_request_urls_either():
    # The OpenAI SDK sends through httpx2, which logs each request URL at INFO like httpx.
    httpx2 = pytest.importorskip("httpx2")
    out = io.StringIO()
    configure_logging(stream=out, json_format=True, level="DEBUG")
    client = httpx2.Client(transport=httpx2.MockTransport(lambda request: httpx2.Response(200)))

    client.get("https://api.example.com/v1/x?api_key=HTTPX2SECRET")

    assert "HTTPX2SECRET" not in out.getvalue()
