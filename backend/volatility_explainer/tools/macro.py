"""get_macro: market context as VIX plus the S&P 500's daily change, each dated.

VIX comes from FRED (yfinance fallback). FRED has no same-day index move, so the S&P 500
always comes from yfinance, whichever source VIX used. The two can describe different
sessions (FRED publishes VIX a day late), so each carries its own date and the model must
not treat an older one as same-day evidence.
"""

import logging
from concurrent.futures import ThreadPoolExecutor

from volatility_explainer.config import get_settings
from volatility_explainer.tools._retry import with_retry
from volatility_explainer.tools._todays_close import history_to_today

_logger = logging.getLogger(__name__)

VIX_SERIES_ID = "VIXCLS"


def _index_closes(symbol: str) -> list[tuple[str, float]]:
    """(date, close) for an index's recent sessions, oldest first, today's close included even
    when yfinance's daily history lags (_todays_close). Raises when there are none."""
    import yfinance as yf

    closes = history_to_today(yf.Ticker(symbol), period="5d", label=f"macro:{symbol}")["Close"].dropna()
    if closes.empty:
        raise ValueError(f"no {symbol} history")
    return [(ts.date().isoformat(), float(close)) for ts, close in closes.items()]


def _fred_vix_closes() -> list[tuple[str, float]] | None:
    """VIX closes from FRED, oldest first; None when FRED isn't configured, failed or is empty."""
    try:
        from volatility_explainer.clients.fred import FredClient

        settings = get_settings()
        if not settings.fred_api_key.get_secret_value():
            return None
        data = FredClient(settings).get_series_observations(VIX_SERIES_ID, limit=5)
        # Newest first; a market holiday is "." instead of a number.
        sessions = [(o["date"], float(o["value"])) for o in data["observations"] if o["value"] != "."]
        return sessions[::-1] or None
    except Exception as exc:  # clients/fred.py strips the key from its errors
        _logger.warning(f"[macro]         fred      FAILED — {exc}")
        return None


def _vix() -> dict:
    sessions, source = _fred_vix_closes(), "fred"
    if sessions is None:
        sessions, source = with_retry(lambda: _index_closes("^VIX"), attempts=2), "yfinance"
    day, current = sessions[-1]
    prev = sessions[-2][1] if len(sessions) >= 2 else None
    return {
        "vix_current": round(current, 2),
        "vix_prev_close": round(prev, 2) if prev is not None else None,
        "vix_change": round(current - prev, 2) if prev is not None else None,
        "vix_date": day,
        "vix_source": source,
    }


def _sp500() -> dict:
    sessions = with_retry(lambda: _index_closes("^GSPC"), attempts=2)
    day, current = sessions[-1]
    prev = sessions[-2][1] if len(sessions) >= 2 else None
    return {
        "sp500_change_pct": round((current - prev) / prev * 100, 2) if prev else None,
        "sp500_date": day,
    }


def fetch_macro() -> dict:
    """VIX and the S&P 500's daily change. Either half can fail alone: its fields are then
    None and the other half still reaches the model. Only both failing is an error."""
    # Independent HTTP calls — fetch in parallel rather than back-to-back.
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = {"vix": pool.submit(_vix), "sp500": pool.submit(_sp500)}

    result: dict = {
        "vix_current": None, "vix_prev_close": None, "vix_change": None,
        "vix_date": None, "vix_source": None,
        "sp500_change_pct": None, "sp500_date": None,
    }
    errors = []
    for name, future in futures.items():
        try:
            result.update(future.result())
        except Exception as exc:
            _logger.warning(f"[macro]         {name:<9} FAILED — {exc}")
            errors.append(str(exc))
    return {"error": errors[0]} if len(errors) == len(futures) else result
