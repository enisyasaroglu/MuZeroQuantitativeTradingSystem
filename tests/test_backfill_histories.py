"""Replaying past days: one portfolio's short or incomplete stock must not affect the others."""

import numpy as np

from src.service.config import PortfolioConfig, Settings
from src.service.daily import backfill
from src.service.store import Store
from tests.test_service import TICKERS, FakeMarket, after_close, synthetic_prices


def test_a_recently_listed_stock_with_a_missing_close_only_affects_its_own_portfolio():
    history = synthetic_prices(320)
    days = history.close.index
    for frame in (history.adjusted, history.close):
        frame.loc[days[:-30], "GLD"] = np.nan   # listed 30 days ago
        frame.loc[days[-1], "GLD"] = np.nan     # and no close yet on the newest day
    store = Store("sqlite://")
    # risk parity needs 61 days
    store.create_portfolio("old_assets", PortfolioConfig(strategy="risk_parity", tickers=("SPY", "TLT")))
    store.create_portfolio("new_listing", PortfolioConfig(strategy="equal_weight", tickers=("SPY", "GLD")))
    settings = Settings(database_url="sqlite://", tickers=TICKERS, strategies=())
    start, last = days[-3].date(), days[-1].date()
    results = backfill(store, settings, FakeMarket(history), start, now=after_close(last))
    done = {(r.portfolio_id, r.date) for r in results if r.status == "completed"}
    assert not [r for r in results if r.status == "failed"]
    assert {d for p, d in done if p == "old_assets"} == {d.date().isoformat() for d in days[-3:]}
    assert {d for p, d in done if p == "new_listing"} == {d.date().isoformat() for d in days[-3:-1]}
