from datetime import datetime
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

import pandas as pd
import pytest
from volatility_explainer.tools import macro

NY = ZoneInfo("America/New_York")
FRED_VIX = {"observations": [  # newest first, as FRED sends it; "." is a market holiday
    {"date": "2026-11-27", "value": "23.81"},
    {"date": "2026-11-26", "value": "."},
    {"date": "2026-11-25", "value": "28.29"},
]}
SP500 = [("2026-11-25", 4000.0), ("2026-11-27", 4040.0)]
VIX = [("2026-11-25", 20.0), ("2026-11-27", 22.0)]


@pytest.fixture(autouse=True)
def no_backoff():
    with patch("volatility_explainer.tools._retry.time.sleep"):
        yield


def _settings(fred_key: str):
    settings = MagicMock()
    settings.fred_api_key.get_secret_value.return_value = fred_key
    return settings


def _ticker(closes, meta=None):
    index = pd.DatetimeIndex([pd.Timestamp(day, tz=NY) for day, _ in closes])
    return MagicMock(
        history=MagicMock(return_value=pd.DataFrame({"Close": [c for _, c in closes]}, index=index)),
        history_metadata=meta or {},
    )


def _quote(day: str, price: float, prev_close: float) -> dict:
    traded_at = datetime.fromisoformat(f"{day}T16:00").replace(tzinfo=NY).timestamp()
    return {"regularMarketTime": traded_at, "regularMarketPrice": price, "previousClose": prev_close}


def fetch(*, fred=None, vix=None, sp500=None):
    """Run fetch_macro with `fred` as FRED's reply (None = no key, an exception = it fails)
    and the two indices as Ticker mocks (None = yfinance raises for that symbol)."""
    tickers = {"^VIX": vix, "^GSPC": sp500}

    def ticker(symbol):
        if tickers[symbol] is None:
            raise RuntimeError(f"{symbol} down")
        return tickers[symbol]

    client = MagicMock()
    if isinstance(fred, Exception):
        client.get_series_observations.side_effect = fred
    else:
        client.get_series_observations.return_value = fred
    with patch("volatility_explainer.tools.macro.get_settings", return_value=_settings("KEY" if fred else "")), \
         patch("volatility_explainer.clients.fred.FredClient", return_value=client), \
         patch("yfinance.Ticker", side_effect=ticker):
        return macro.fetch_macro()


def test_sp500_is_present_when_vix_comes_from_fred():
    """The bug: with a FRED key set, production never fetched the S&P 500 at all, though the
    tool tells the model it does (327 of the first 339 eval fixtures had no S&P figure)."""
    result = fetch(fred=FRED_VIX, sp500=_ticker(SP500))

    assert result == {
        "vix_current": 23.81, "vix_prev_close": 28.29, "vix_change": -4.48,
        "vix_date": "2026-11-27", "vix_source": "fred",
        "sp500_change_pct": 1.0, "sp500_date": "2026-11-27",
    }


def test_both_sources_return_the_same_fields():
    from_fred = fetch(fred=FRED_VIX, sp500=_ticker(SP500))
    from_yfinance = fetch(vix=_ticker(VIX), sp500=_ticker(SP500))

    assert from_fred.keys() == from_yfinance.keys()
    assert from_yfinance["vix_source"] == "yfinance"
    assert (from_yfinance["vix_current"], from_yfinance["vix_change"]) == (22.0, 2.0)


@pytest.mark.parametrize("fred", [RuntimeError("boom"), {"observations": []},
                                  {"observations": [{"date": "2026-11-26", "value": "."}]}])
def test_fred_failing_or_empty_falls_back_to_yfinance(fred):
    result = fetch(fred=fred, vix=_ticker(VIX), sp500=_ticker(SP500))

    assert result["vix_source"] == "yfinance"
    assert result["vix_current"] == 22.0


def test_todays_close_is_joined_when_the_daily_history_lags():
    """After the close the history can still end yesterday; the quote already has today."""
    result = fetch(fred=FRED_VIX, sp500=_ticker(SP500, _quote("2026-11-30", 4120.8, 4040.0)))

    assert (result["sp500_change_pct"], result["sp500_date"]) == (2.0, "2026-11-30")


def test_a_quote_from_the_last_session_adds_nothing():
    result = fetch(fred=FRED_VIX, sp500=_ticker(SP500, _quote("2026-11-27", 4040.0, 4000.0)))

    assert (result["sp500_change_pct"], result["sp500_date"]) == (1.0, "2026-11-27")


def test_a_quote_whose_previous_close_disagrees_is_not_joined():
    """The history is missing sessions, so the quote's move would span more than a day."""
    result = fetch(fred=FRED_VIX, sp500=_ticker(SP500, _quote("2026-12-04", 4500.0, 4400.0)))

    assert result["sp500_date"] == "2026-11-27"


def test_vix_survives_the_sp500_failing():
    result = fetch(fred=FRED_VIX, sp500=None)

    assert result["vix_current"] == 23.81
    assert (result["sp500_change_pct"], result["sp500_date"]) == (None, None)
    assert "error" not in result


def test_sp500_survives_vix_failing():
    result = fetch(fred=RuntimeError("boom"), vix=None, sp500=_ticker(SP500))

    assert result["sp500_change_pct"] == 1.0
    assert result["vix_current"] is None
    assert "error" not in result


def test_everything_failing_returns_an_error_dict_not_an_exception():
    assert fetch() == {"error": "^VIX down"}


def test_single_day_history_yields_none_deltas_not_a_crash():
    result = fetch(vix=_ticker(VIX[-1:]), sp500=_ticker(SP500[-1:]))

    assert result["vix_current"] == 22.0
    assert (result["vix_prev_close"], result["vix_change"], result["sp500_change_pct"]) == (None, None, None)
