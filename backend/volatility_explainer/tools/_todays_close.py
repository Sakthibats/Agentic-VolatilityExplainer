"""Join a live quote onto yfinance's daily history, shared by price.py, macro.py and sector.py.

After the close, yfinance's daily history can still end at the PREVIOUS session while the
quote already shows today's. Every change computed from that history would then describe
yesterday's move as today's, so the quote is added as today's close first.
"""

import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo

_logger = logging.getLogger(__name__)

MARKET_TZ = ZoneInfo("America/New_York")

# How far yfinance's last close may sit from the quote's previous close for the quote to be
# taken as the very next session. Wider than rounding because yfinance closes are
# dividend-adjusted; narrow enough that a history missing several days is not bridged.
_PREV_CLOSE_TOLERANCE = 0.02


def with_todays_close(hist, quote: dict, label: str = ""):
    """`hist` with the quote {"t", "price", "prev_close"} added as today's close, if missing.

    The quote is added only when it is from a later trading day than the last bar (by the
    quote's own timestamp in New York time, so weekends, holidays and pre-market quotes,
    which still carry the last session's trade, add nothing) and its previous close matches
    that last bar. Otherwise the history is returned unchanged.

    On the first 168 eval fixtures, recorded at 16:30 ET, 136 had a lagging history.
    """
    traded_at, price, prev_close = quote.get("t"), quote.get("price"), quote.get("prev_close")
    if hist is None or hist.empty or not traded_at or not price or not prev_close:
        return hist
    closes = hist["Close"].dropna()
    if closes.empty:
        return hist
    last_bar = closes.index[-1]
    quote_day = datetime.fromtimestamp(traded_at, tz=MARKET_TZ).date()
    if quote_day <= last_bar.date():
        return hist
    if abs(float(closes.iloc[-1]) - prev_close) / prev_close > _PREV_CLOSE_TOLERANCE:
        _logger.warning(f"[{label}]  history ends {last_bar.date()}, quote is {quote_day}, "
              f"but closes disagree ({float(closes.iloc[-1]):.2f} vs {prev_close:.2f}); not joined")
        return hist
    import pandas as pd

    today = pd.DataFrame({"Close": [float(price)]},
                         index=pd.DatetimeIndex([pd.Timestamp(quote_day, tz=last_bar.tz)]))
    return pd.concat([hist, today])


def yf_quote(source, prev_close_key: str) -> dict:
    """The regular-session quote in a yfinance `info` or `history_metadata` dict, in
    with_todays_close's shape. {} when `source` isn't a dict."""
    if not isinstance(source, dict):
        return {}
    return {"t": source.get("regularMarketTime"), "price": source.get("regularMarketPrice"),
            "prev_close": source.get(prev_close_key)}


def history_to_today(yf_ticker, *, period: str, label: str):
    """yf_ticker's daily history, with today's close joined from its own quote if it lags.

    Reading the quote costs one more Yahoo request, so it is skipped when the history already
    has a bar for today (always so during market hours). If that request fails the history
    is returned as it is: callers report the date it ends on.
    """
    hist = yf_ticker.history(period=period)
    last = last_session(hist)
    if last is None or last >= datetime.now(MARKET_TZ).date():
        return hist
    try:
        quote = yf_quote(yf_ticker.history_metadata, "previousClose")
    except Exception as exc:
        _logger.warning(f"[{label}]  yfinance quote FAILED — {exc}")
        return hist
    return with_todays_close(hist, quote, label)


def last_session(hist) -> date | None:
    """The date of the last session with a close in `hist`."""
    if hist is None or hist.empty:
        return None
    closes = hist["Close"].dropna()
    return None if closes.empty else closes.index[-1].date()
