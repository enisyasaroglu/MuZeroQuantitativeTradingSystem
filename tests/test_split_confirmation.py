"""Shares change only when the price source reports a split that matches the change in its prices.
A corrected bad price is not a split, and a rescaled history without a reported split is not traded on."""

from dataclasses import replace

import pandas as pd
import pytest

from src.service.config import PortfolioConfig, RiskLimits, Settings
from src.service.daily import run_daily, trade_portfolio_day
from src.service.market_data import DataError, clean_history
from src.service.store import Store
from tests.test_service import TICKERS, after_close, synthetic_prices

PRICES = synthetic_prices(120)
DAYS = PRICES.close.index
NO_SPLITS = pd.DataFrame(0.0, index=DAYS, columns=TICKERS)
LIMITS = RiskLimits(max_weight=1.0, max_drawdown=1.0, max_daily_loss=1.0, rebalance_frequency="monthly")


def scaled(rows, factor, splits=NO_SPLITS):
    """PRICES with SPY multiplied by `factor` on `rows`."""
    adjusted, close = PRICES.adjusted.copy(), PRICES.close.copy()
    for frame in (adjusted, close):
        frame.iloc[rows, frame.columns.get_loc("SPY")] *= factor
    return replace(PRICES, adjusted=adjusted, close=close, splits=splits)


def reported(row, ratio):
    splits = NO_SPLITS.copy()
    splits.iloc[row, splits.columns.get_loc("SPY")] = ratio
    return splits


def portfolio(limits=LIMITS, upto=63):
    """Invested by day 63; days 62 to `upto` are recorded at the right prices."""
    store = Store("sqlite://")
    store.create_portfolio("pf", PortfolioConfig("equal_weight", tickers=TICKERS, risk=limits))
    for i in range(62, upto + 1):
        trade(store, i, PRICES)
    return store


def trade(store, i, history):
    return trade_portfolio_day(store, "pf", history.up_to(DAYS[i].date()), "live")


def events(store, rule):
    return [e for e in store.recent_risk_events("pf", 100) if e["rule"] == rule]


@pytest.mark.parametrize("factor", [0.7, 1.4])
def test_a_corrected_price_is_not_a_split(factor):
    normal, store = portfolio(upto=65), portfolio()
    trade(store, 64, scaled([64], factor))
    result = trade(store, 65, PRICES)
    assert store.state("pf").positions == pytest.approx(normal.state("pf").positions)
    assert store.state("pf").equity == pytest.approx(normal.state("pf").equity)
    assert not events(store, "split") and events(store, "price_corrected")[0]["symbol"] == "SPY"
    assert any("price corrected" in note for note in result.notes)  # sent as an alert
    # The day's return is measured from the corrected value, not from the wrong one.
    before = store.state("pf").equity / (1 + result.day_return)
    assert before == pytest.approx(portfolio(upto=64).state("pf").equity)


def test_a_corrected_high_price_does_not_look_like_a_crash():
    limits = replace(LIMITS, max_drawdown=0.10, max_daily_loss=0.05)
    store = portfolio(limits)
    trade(store, 64, scaled([64], 2.0))
    trade(store, 65, PRICES)
    assert not store.portfolio("pf")["kill_switch"] and not events(store, "max_daily_loss")
    assert store.state("pf").peak_equity == pytest.approx(portfolio(limits, 65).state("pf").peak_equity)


@pytest.mark.parametrize("ratio", [10.0, 1.5, 1.05, 0.1])
def test_a_reported_split_changes_the_shares_by_its_ratio(ratio):
    store = portfolio(upto=64)
    held, equity = store.state("pf").positions["SPY"], portfolio(upto=65).state("pf").equity
    trade(store, 65, scaled(slice(None), 1 / ratio, reported(65, ratio)))
    assert store.state("pf").positions["SPY"] == pytest.approx(held * ratio)
    # The day's own price is scaled too, so the value is unchanged.
    assert store.state("pf").equity == pytest.approx(equity)
    assert events(store, "split") and not events(store, "price_corrected")


def test_a_reported_split_that_does_not_match_the_prices_changes_nothing():
    store = portfolio()
    trade(store, 64, scaled([64], 0.7))
    held = store.state("pf").positions["SPY"]
    trade(store, 65, replace(PRICES, splits=reported(65, 10.0)))
    assert store.state("pf").positions["SPY"] == held and not events(store, "split")


def test_rescaled_prices_without_a_reported_split_wait_for_the_report():
    store = portfolio(upto=64)
    before = store.state("pf")
    with pytest.raises(DataError, match="no split"):
        trade(store, 65, scaled(slice(None), 0.1))
    assert store.state("pf") == before  # nothing recorded
    trade(store, 65, scaled(slice(None), 0.1, reported(65, 10.0)))
    assert store.state("pf").positions["SPY"] == pytest.approx(before.positions["SPY"] * 10)


def test_a_split_after_a_missed_session_is_applied_once_in_the_catch_up(tmp_path):
    store = portfolio(upto=64)
    held = store.state("pf").positions["SPY"]
    after = scaled(slice(None), 0.1, reported(67, 10.0))

    class Source:
        def history(self, tickers, start, end):
            return replace(after.up_to(end), bars=None).select(tickers)

    settings = Settings(database_url="sqlite://", tickers=TICKERS, strategies=())
    results = [r for r in run_daily(store, settings, Source(), now=after_close(DAYS[67])) if r.portfolio_id == "pf"]
    assert [r.status for r in results] == ["completed"] * 3
    assert store.state("pf").positions["SPY"] == pytest.approx(held * 10) and len(events(store, "split")) == 1


def test_a_split_on_an_incomplete_day_is_kept():
    history = scaled(slice(None), 0.1, reported(64, 10.0))
    history.close.iloc[64, 1] = float("nan")
    cleaned = clean_history(history, list(TICKERS), DAYS[65].date())
    store = portfolio(upto=63)
    held = store.state("pf").positions["SPY"]
    trade(store, 65, cleaned)
    assert DAYS[64] not in cleaned.close.index
    assert store.state("pf").positions["SPY"] == pytest.approx(held * 10)
