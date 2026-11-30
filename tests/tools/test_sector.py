from datetime import datetime
from unittest.mock import MagicMock, PropertyMock, patch
from zoneinfo import ZoneInfo

import pandas as pd
from volatility_explainer.tools import sector


def _make_hist(closes: list[float]) -> pd.DataFrame:
    index = pd.date_range(end=pd.Timestamp.today(), periods=len(closes), freq="D")
    return pd.DataFrame({"Close": closes}, index=index)


def _mock_yf_ticker(info: dict, hist: pd.DataFrame):
    yf_ticker = MagicMock()
    yf_ticker.info = info
    yf_ticker.history.return_value = hist
    return yf_ticker


def test_maps_sector_to_correct_etf_and_computes_relative_move():
    stock_hist = _make_hist([100.0, 110.0])  # +10% on 1d
    etf_hist = _make_hist([50.0, 52.0])  # +4% on 1d

    stock_ticker = _mock_yf_ticker({"sector": "Technology"}, stock_hist)
    etf_ticker = MagicMock()
    etf_ticker.history.return_value = etf_hist

    def side_effect(symbol):
        return etf_ticker if symbol == "XLK" else stock_ticker

    with patch("yfinance.Ticker", side_effect=side_effect):
        result = sector.fetch_sector_comparison("TEST")

    assert result["sector"] == "Technology"
    assert result["sector_etf"] == "XLK"
    assert result["comparison"]["1d"]["stock_change_pct"] == 10.0
    assert result["comparison"]["1d"]["sector_etf_change_pct"] == 4.0
    assert result["comparison"]["1d"]["relative_to_sector_pct"] == 6.0


def test_unknown_sector_returns_error_not_exception():
    stock_ticker = _mock_yf_ticker({"sector": "Not A Real Sector"}, _make_hist([100.0, 101.0]))

    with patch("yfinance.Ticker", return_value=stock_ticker):
        result = sector.fetch_sector_comparison("TEST")

    assert "error" in result
    assert "sector_etf" not in result


def test_missing_horizon_data_is_none_not_missing_key():
    stock_hist = _make_hist([100.0, 110.0])
    etf_hist = _make_hist([50.0, 52.0])

    stock_ticker = _mock_yf_ticker({"sector": "Technology"}, stock_hist)
    etf_ticker = MagicMock()
    etf_ticker.history.return_value = etf_hist

    def side_effect(symbol):
        return etf_ticker if symbol == "XLK" else stock_ticker

    with patch("yfinance.Ticker", side_effect=side_effect):
        result = sector.fetch_sector_comparison("TEST")

    # Only 2 days of history — 1y (needs 253 points) can't be computed, but the
    # horizon key must still be present with None values rather than dropped.
    assert result["comparison"]["1y"]["stock_change_pct"] is None
    assert result["comparison"]["1y"]["relative_to_sector_pct"] is None


def test_exception_from_yfinance_is_caught():
    with patch("yfinance.Ticker", side_effect=RuntimeError("boom")):
        result = sector.fetch_sector_comparison("TEST")

    assert result == {"ticker": "TEST", "error": "boom"}


# ---------------------------------------------------------------------------
# yfinance's daily history lagging a session after the close
# ---------------------------------------------------------------------------

NY = ZoneInfo("America/New_York")
DAYS = ["2026-10-20", "2026-10-21"]


def _dated_hist(closes: list[float], days: list[str] = DAYS) -> pd.DataFrame:
    return pd.DataFrame({"Close": closes}, index=pd.DatetimeIndex([pd.Timestamp(d, tz=NY) for d in days]))


def _quote(prev_key: str, price: float, prev_close: float, day: str = "2026-10-22") -> dict:
    traded_at = datetime.fromisoformat(f"{day}T16:00").replace(tzinfo=NY).timestamp()
    return {"regularMarketTime": traded_at, "regularMarketPrice": price, prev_key: prev_close}


def _compare(stock_info: dict, stock_hist, etf) -> dict:
    stock = _mock_yf_ticker({"sector": "Technology", **stock_info}, stock_hist)
    with patch("yfinance.Ticker", side_effect=lambda symbol: etf if symbol == "XLK" else stock):
        return sector.fetch_sector_comparison("MTSI")


def _etf(hist, metadata) -> MagicMock:
    etf = MagicMock()
    etf.history.return_value = hist
    etf.history_metadata = metadata
    return etf


# MTSI on 2026-10-22, to scale: the histories end on the 21st, when the stock (+4%) and the
# sector (+1.67%) both rose; on the 22nd they fell 15.87% and 3.29%.
LAGGING_STOCK = _dated_hist([96.15, 100.0])
LAGGING_ETF = _dated_hist([98.36, 100.0])
STOCK_QUOTE = _quote("regularMarketPreviousClose", 84.13, 100.0)
ETF_QUOTE = _quote("previousClose", 96.71, 100.0)


def test_a_lagging_history_reports_todays_moves_not_yesterdays():
    """The bug: the app told readers MTSI fell against a RISING sector on a day tech fell 3.3%."""
    result = _compare(STOCK_QUOTE, LAGGING_STOCK, _etf(LAGGING_ETF, ETF_QUOTE))

    assert result["comparison"]["1d"] == {
        "stock_change_pct": -15.87, "sector_etf_change_pct": -3.29, "relative_to_sector_pct": -12.58,
    }
    assert result["stock_session_date"] == result["sector_session_date"] == "2026-10-22"


def test_moves_from_different_sessions_are_never_subtracted():
    """Only the stock's quote could be joined: each side keeps its own date, no relative move."""
    result = _compare(STOCK_QUOTE, LAGGING_STOCK, _etf(LAGGING_ETF, {}))

    assert (result["stock_session_date"], result["sector_session_date"]) == ("2026-10-22", "2026-10-21")
    assert all(row["relative_to_sector_pct"] is None for row in result["comparison"].values())
    assert result["comparison"]["1d"]["sector_etf_change_pct"] == 1.67


def test_etf_quote_failing_keeps_the_comparison():
    etf = _etf(LAGGING_ETF, {})
    type(etf).history_metadata = PropertyMock(side_effect=RuntimeError("rate limited"))

    result = _compare(STOCK_QUOTE, LAGGING_STOCK, etf)

    assert "error" not in result
    assert result["sector_session_date"] == "2026-10-21"


def test_quotes_from_the_last_recorded_session_add_nothing():
    """Weekends, holidays and pre-market: the quote still carries the history's last session."""
    result = _compare(
        _quote("regularMarketPreviousClose", 100.0, 96.15, day="2026-10-21"), LAGGING_STOCK,
        _etf(LAGGING_ETF, _quote("previousClose", 100.0, 98.36, day="2026-10-21")),
    )

    assert result["comparison"]["1d"]["sector_etf_change_pct"] == 1.67
    assert result["stock_session_date"] == result["sector_session_date"] == "2026-10-21"


def test_no_extra_request_when_the_history_already_has_today():
    etf = _etf(_make_hist([50.0, 52.0]), {})
    metadata = PropertyMock(return_value={})
    type(etf).history_metadata = metadata
    today = datetime.now(NY).date()
    etf.history.return_value.index = pd.DatetimeIndex(
        [pd.Timestamp(today, tz=NY) - pd.Timedelta(days=1), pd.Timestamp(today, tz=NY)])

    _compare({}, _make_hist([100.0, 110.0]), etf)

    metadata.assert_not_called()
