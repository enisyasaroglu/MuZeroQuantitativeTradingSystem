"""Downtime, suspicious prices and the luck check."""

import time
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from src.service.config import PortfolioConfig, Settings
from src.service.daily import run_daily
from src.service.luck import luck_check, spa_test
from src.service.market_data import suspect_prices
from src.service.store import Store
from tests.test_service import TICKERS, FakeMarket, after_close, synthetic_prices

SETTINGS = Settings(database_url="sqlite://", tickers=TICKERS, strategies=())


def new_store():
    store = Store("sqlite://")
    store.create_portfolio("pp", PortfolioConfig(strategy="momentum", tickers=TICKERS))
    return store


def run(store, history, day):
    return run_daily(store, SETTINGS, FakeMarket(history), now=after_close(day))


def ledger(store):
    return [(r["date"], round(r["equity"], 6), round(r["cash"], 6)) for r in store.equity_curve("pp")]


def test_missed_sessions_are_replayed_exactly_as_if_the_service_had_run():
    history = synthetic_prices(320)
    days = [d.date() for d in history.close.index[-5:]]
    always, off = new_store(), new_store()
    for day in days:
        run(always, history, day)
    run(off, history, days[0])
    results = run(off, history, days[-1])  # off for three sessions
    assert ledger(off) == ledger(always)
    assert [r["source"] for r in off.equity_curve("pp")] == ["live"] + ["backfill"] * 3 + ["live"]
    assert results[0].date == days[-1].isoformat()  # the newest day is reported first
    assert not [o for o in off.recent_orders("pp", 1000) if o["status"] == "cancelled"]


def test_a_portfolio_paused_meanwhile_is_not_replayed():
    history = synthetic_prices(320)
    days = [d.date() for d in history.close.index[-4:]]
    store = new_store()
    run(store, history, days[0])
    time.sleep(1.1)  # the audit log is kept to the second
    store.set_active("pp", False, "test")
    store.set_active("pp", True, "test")
    run(store, history, days[-1])
    assert [r["date"] for r in store.equity_curve("pp")] == [days[0].isoformat(), days[-1].isoformat()]


def with_close(history, row, symbol, factor):
    close, adjusted = history.close.copy(), history.adjusted.copy()
    for frame in (close, adjusted):
        frame.iloc[row, frame.columns.get_loc(symbol)] *= factor
    return replace(history, close=close, adjusted=adjusted)


def test_a_suspicious_price_is_held_back_and_filled_in_once_corrected():
    history = synthetic_prices(320)
    days = [d.date() for d in history.close.index[-3:]]
    store, bad = new_store(), with_close(history, -2, TICKERS[0], 0.1)
    run(store, history, days[0])
    result = run(store, bad, days[1])[0]
    assert result.status == "failed" and "suspicious" in result.message
    assert run(store, bad, days[2])[0].status == "failed"  # it jumped back: still not confirmed
    run(store, history, days[2])
    assert [r["date"] for r in store.equity_curve("pp")] == [d.isoformat() for d in days]


def test_a_real_crash_is_confirmed_by_the_next_session():
    index = pd.bdate_range("2026-01-05", periods=4)
    crash = pd.DataFrame({"A": [100.0, 100.0, 45.0, 46.0]}, index=index)
    assert "A" in suspect_prices(crash.iloc[:3])
    assert suspect_prices(crash, "2026-01-06") == {}
    assert suspect_prices(pd.DataFrame({"A": [100.0, 65.0]}, index=index[:2])) == {}


def test_spa_finds_a_real_edge_but_not_the_best_of_many_lucky_ones():
    rng = np.random.default_rng(1)
    noise = rng.normal(0, 0.01, (1500, 40))
    noise -= noise.mean(axis=0) - rng.normal(0, 0.01 / np.sqrt(1500), 40)
    assert spa_test(noise) > 0.05
    skilled = noise.copy()
    skilled[:, 3] += 0.0015
    assert spa_test(skilled) < 0.01
    assert spa_test(noise - 0.001) == pytest.approx(1.0, abs=0.05)  # all worse than the benchmark


def test_spa_rejects_about_as_often_as_it_should_without_skill():
    rng = np.random.default_rng(2)
    rejected = [spa_test(rng.normal(0, 0.01, (500, 10)), samples=300, seed=i) < 0.05 for i in range(200)]
    assert np.mean(rejected) < 0.11


def test_luck_check_ignores_risk_taken_copies_of_spy_and_short_histories():
    index = pd.bdate_range("2023-01-02", periods=600)
    rng = np.random.default_rng(3)
    spy = pd.Series(100 * np.cumprod(1 + rng.normal(0.0005, 0.01, 600)), index=index)
    double = pd.Series(100 * np.cumprod(1 + 2 * spy.pct_change().fillna(0) + rng.normal(0, 0.002, 600)), index=index)
    result = luck_check({"copy": spy * 3, "double": double, "new": double.iloc[-50:]}, spy, pd.Series(0.0, index=index))
    assert result["tested"] == 1 and result["best"] == "double" and result["p_value"] > 0.05
    assert luck_check({"new": double.iloc[-50:]}, spy, pd.Series(0.0, index=index)) is None
