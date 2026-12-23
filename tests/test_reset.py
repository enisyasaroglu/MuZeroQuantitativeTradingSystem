"""Resetting portfolios so they can be replayed from one common start date."""

import os

import pytest

from src.service.__main__ import main
from src.service.config import PortfolioConfig
from src.service.daily import trade_portfolio_day
from src.service.store import Store
from tests.test_migrations import row_counts, traded
from tests.test_service import TICKERS, synthetic_prices


def test_a_reset_deletes_the_trading_record_and_keeps_the_configuration(tmp_path):
    url = f"sqlite:///{tmp_path / 'trading.db'}"
    store = traded(url)
    store.create_portfolio("other", PortfolioConfig("equal_weight", tickers=TICKERS))
    history = synthetic_prices(60)
    trade_portfolio_day(store, "other", history.up_to(history.close.index[-1].date()))
    store.set_kill_switch("ew", True, "test")
    config = store.portfolio_config("ew")

    assert store.reset_portfolio("ew", "common start") > 0
    assert store.state("ew").date is None and store.equity_curve("ew") == []
    assert store.recent_orders("ew") == [] and store.recent_risk_events("ew") == []
    assert store.portfolio_config("ew") == config
    assert not store.portfolio("ew")["kill_switch"]
    assert any(c["field"] == "reset" for c in store.changes("ew"))
    assert store.equity_curve("other"), "other portfolios are untouched"

    # replayed from the start, the reset portfolio trades again like a new one
    trade_portfolio_day(store, "ew", history.up_to(history.close.index[-3].date()))
    assert len(store.equity_curve("ew")) == 1


def test_a_broker_portfolio_cannot_be_reset(tmp_path, monkeypatch):
    store = traded(f"sqlite:///{tmp_path / 'trading.db'}")
    real = store.portfolio_config
    monkeypatch.setattr(store, "portfolio_config", lambda pid: PortfolioConfig(
        "equal_weight", tickers=TICKERS, broker="alpaca_paper", execution="next_close") if pid == "ew" else real(pid))
    with pytest.raises(ValueError, match="broker account"):
        store.reset_portfolio("ew", "no")


def test_the_reset_command_backs_up_first(tmp_path, monkeypatch, capsys):
    url = f"sqlite:///{tmp_path / 'trading.db'}"
    traded(url)
    monkeypatch.setenv("TRADING_DATABASE_URL", url)
    monkeypatch.setenv("TRADING_BACKUP_DIR", str(tmp_path / "backups"))
    assert main(["reset", "--portfolio", "nope", "--reason", "x"]) == 2
    assert main(["reset", "--all", "--reason", "common start"]) == 0
    out = capsys.readouterr().out
    assert "ew: reset" in out and "backfill --start" in out
    assert [f for f in os.listdir(tmp_path / "backups") if f.endswith("-before-reset.db")]
    assert row_counts(url)["equity"] == 0 and row_counts(url)["portfolios"] == 1
    assert Store(url).portfolio("ew") is not None
