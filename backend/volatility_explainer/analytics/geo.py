"""The visitor's country, from their IP address: the only location this app records.

Looked up in a local copy of DB-IP's free "IP to Country Lite" database (CC BY 4.0, IP
geolocation by https://db-ip.com), so no address is sent to a third party. The address goes no
further than the lookup: callers get an ISO 3166-1 alpha-2 code ("SG") or None, and never log or
store the IP itself (PRIVACY.md).

The database is downloaded when the Docker image is built (run as a script, below) and found
through GEOIP_DB_PATH. Without it (local runs, or a failed download) every lookup is None:
the country is optional, like every other data source.

Stdlib-only at import time, so the Docker build can run this file before the app's
dependencies are on the path.
"""

from __future__ import annotations

import gzip
import ipaddress
import logging
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

_logger = logging.getLogger(__name__)

# Published monthly; a new month's file appears a day or so into the month.
_DB_URL = "https://download.db-ip.com/free/dbip-country-lite-{month}.mmdb.gz"
_DOWNLOAD_TIMEOUT_SECONDS = 60
# DB-IP answers 403 to Python's default User-Agent ("Python-urllib/3.x").
_USER_AGENT = "market-explainer-build/1.0"
# Every MaxMind-format database carries this marker in its metadata section.
_MMDB_MARKER = b"\xab\xcd\xefMaxMind.com"


@lru_cache(maxsize=1)
def _reader() -> Any:
    """The open database, or None when it isn't configured or can't be read. Opened once."""
    from volatility_explainer.config import get_settings

    path = get_settings().geoip_db_path
    if not path:
        return None
    try:
        import maxminddb

        return maxminddb.open_database(path)
    except Exception as exc:  # a missing or corrupt file costs the country, nothing else
        _logger.warning(f"[geo] country database unavailable ({type(exc).__name__}); country not recorded")
        return None


def client_ip(forwarded_for: str | None, peer: str | None) -> str | None:
    """The address the request came from.

    Cloud Run's front end appends the connecting client's address to X-Forwarded-For; entries
    before it were sent by the client and can be forged. So: the right-most public address in
    the header, else the TCP peer (local runs, no proxy). Behind a load balancer, which appends
    its own address after the client's, this would need to skip one more entry.
    """
    for entry in reversed((forwarded_for or "").split(",")):
        candidate = entry.strip()
        if _is_public(candidate):
            return candidate
    return peer


def _is_public(ip: str) -> bool:
    try:
        return ipaddress.ip_address(ip).is_global
    except ValueError:
        return False


def country_of(ip: str | None) -> str | None:
    """ISO 3166-1 alpha-2 country code, or None: no address, a private one, no database, or
    no match. Never raises."""
    if not ip or not _is_public(ip):
        return None
    reader = _reader()
    if reader is None:
        return None
    try:
        record = reader.get(ip) or {}
        code = (record.get("country") or {}).get("iso_code")
    except Exception:  # a malformed record is no answer
        return None
    return code if isinstance(code, str) and len(code) == 2 else None


def download_database(path: str, today: date | None = None) -> bool:
    """Save the newest monthly database to `path`: this month's, else last month's. Returns
    whether one was saved. Never raises: the build goes on without it."""
    today = today or date.today()
    last_month = today.replace(day=1) - timedelta(days=1)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    for month in (today, last_month):
        url = _DB_URL.format(month=month.strftime("%Y-%m"))
        request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=_DOWNLOAD_TIMEOUT_SECONDS) as response:
                data = gzip.decompress(response.read())
        except (OSError, EOFError) as exc:  # URLError, timeouts and bad gzip are all OSError
            status = f" {exc.code}" if isinstance(exc, urllib.error.HTTPError) else ""
            _logger.warning(f"[geo] {url} failed — {type(exc).__name__}{status}")
            continue
        if _MMDB_MARKER not in data[-128 * 1024:]:
            _logger.warning(f"[geo] {url} is not a MaxMind-format database")
            continue
        target.write_bytes(data)
        _logger.info(f"[geo] saved {url} ({len(data) / 1e6:.1f} MB)")
        return True
    _logger.warning("[geo] no country database saved; the country will not be recorded")
    return False


if __name__ == "__main__":  # Dockerfile: python .../analytics/geo.py /geo/<file>.mmdb
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    download_database(sys.argv[1])
