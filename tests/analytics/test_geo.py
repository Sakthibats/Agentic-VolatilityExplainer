"""analytics/geo.py: which address counts, the country lookup, and the build-time download.

The database is a fake throughout: tests never read a real one or touch the network.
"""

from __future__ import annotations

import gzip
import io
import urllib.error
from datetime import date

import pytest
from volatility_explainer.analytics import geo

SG_IP, US_IP = "103.6.151.4", "8.8.8.8"


class _FakeDb:
    def __init__(self, records: dict | None = None, *, broken: bool = False):
        self.records = records or {}
        self.broken = broken
        self.asked: list[str] = []

    def get(self, ip):
        self.asked.append(ip)
        if self.broken:
            raise ValueError("corrupt search tree")
        return self.records.get(ip)


@pytest.fixture
def db(monkeypatch):
    fake = _FakeDb({SG_IP: {"country": {"iso_code": "SG"}}, US_IP: {"continent": {"code": "NA"}}})
    monkeypatch.setattr(geo, "_reader", lambda: fake)
    return fake


# ── which address counts ────────────────────────────────────────────────────────


def test_the_address_cloud_run_appended_counts_not_one_the_client_sent():
    # A client can send its own X-Forwarded-For; Cloud Run appends the real address after it.
    assert geo.client_ip(f"{US_IP}, {SG_IP}", peer="169.254.1.1") == SG_IP


def test_private_and_garbled_entries_are_skipped():
    assert geo.client_ip(f"{SG_IP}, 10.0.0.7, not-an-ip", peer=None) == SG_IP


def test_without_a_usable_header_the_peer_counts():
    assert geo.client_ip(None, peer="127.0.0.1") == "127.0.0.1"
    assert geo.client_ip("unknown", peer="127.0.0.1") == "127.0.0.1"


# ── the lookup ──────────────────────────────────────────────────────────────────


def test_a_public_address_gives_its_country_code(db):
    assert geo.country_of(SG_IP) == "SG"


@pytest.mark.parametrize("ip", [None, "", "127.0.0.1", "10.1.2.3", "::1", "garbage"])
def test_no_or_private_address_is_no_country_and_no_lookup(db, ip):
    assert geo.country_of(ip) is None
    assert db.asked == []


def test_a_record_without_a_country_or_an_unknown_address_is_none(db):
    assert geo.country_of(US_IP) is None  # continent only
    assert geo.country_of("1.0.0.1") is None  # not in the database


def test_a_corrupt_database_is_no_country_not_an_error(monkeypatch):
    monkeypatch.setattr(geo, "_reader", lambda: _FakeDb(broken=True))
    assert geo.country_of(SG_IP) is None


def _settings(monkeypatch, path: str):
    from types import SimpleNamespace

    from volatility_explainer import config

    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(geoip_db_path=path))


def test_without_a_configured_database_nothing_is_opened(monkeypatch):
    _settings(monkeypatch, "")
    assert geo._reader() is None
    assert geo.country_of(SG_IP) is None


def test_a_missing_database_file_logs_once_and_gives_no_country(monkeypatch, tmp_path, caplog):
    _settings(monkeypatch, str(tmp_path / "absent.mmdb"))
    with caplog.at_level("WARNING", logger=geo.__name__):
        assert geo.country_of(SG_IP) is None
        assert geo.country_of(SG_IP) is None  # the failed open is remembered, not retried
    assert caplog.text.count("country database unavailable") == 1


# ── the build-time download ─────────────────────────────────────────────────────

_MMDB = b"\x00" * 64 + geo._MMDB_MARKER + b"metadata"


def _serve(monkeypatch, responses: dict[str, bytes]) -> list[str]:
    """urlopen that answers only the URLs given (gzipped) and 404s the rest."""
    asked: list[str] = []

    def urlopen(request, timeout):
        # DB-IP refuses Python's default User-Agent with a 403.
        assert not request.get_header("User-agent", "").startswith("Python-urllib")
        url = request.full_url
        asked.append(url)
        if url not in responses:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        return io.BytesIO(gzip.compress(responses[url]))

    monkeypatch.setattr(geo.urllib.request, "urlopen", urlopen)
    return asked


def test_early_in_a_month_last_months_database_is_used(monkeypatch, tmp_path):
    november = geo._DB_URL.format(month="2026-11")
    asked = _serve(monkeypatch, {november: _MMDB})
    target = tmp_path / "geo" / "country.mmdb"

    assert geo.download_database(str(target), today=date(2026, 12, 1)) is True
    assert asked == [geo._DB_URL.format(month="2026-12"), november]
    assert target.read_bytes() == _MMDB


def test_a_failed_download_saves_nothing_and_does_not_raise(monkeypatch, tmp_path):
    _serve(monkeypatch, {})
    target = tmp_path / "geo" / "country.mmdb"

    assert geo.download_database(str(target), today=date(2026, 12, 27)) is False
    assert not target.exists()
    assert target.parent.is_dir()  # the Dockerfile copies the folder, so it must exist


def test_a_download_that_is_not_a_database_is_rejected(monkeypatch, tmp_path):
    december = geo._DB_URL.format(month="2026-12")
    _serve(monkeypatch, {december: b"<html>rate limited</html>"})
    target = tmp_path / "country.mmdb"

    assert geo.download_database(str(target), today=date(2026, 12, 27)) is False
    assert not target.exists()
