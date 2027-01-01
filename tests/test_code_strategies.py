"""Strategies written in the Strategy Builder: the sandbox's guards and error
reporting, no look-ahead, versioning, the schema migration, equivalence of
backtests and live trading, and the API."""

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from src.service.code_strategy import CodeStrategy, StrategyCodeError, run_sandbox
from src.service.config import PortfolioConfig, Settings
from src.service.daily import backfill
from src.service.market_data import PriceHistory
from src.service.store import Store
from src.service.strategies import get_strategy
from src.service.strategy_library import TEMPLATES

TICKERS = ["SPY", "EFA", "EEM", "IEF", "TLT", "GLD"]
MOMENTUM = '''
def initialize(context):
    context.lookback = 30

def target_weights(context, data):
    scores = momentum(data.history(), 20)
    print("best", top(scores, 1))
    return equal_weight(top(scores[scores > 0], 2))
'''


def prices(days=300, seed=0):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2024-01-01", periods=days)
    frame = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, (days, len(TICKERS))), axis=0)),
                         index=index, columns=TICKERS)
    return frame


def run(code, frame=None, days=1, **kwargs):
    frame = prices() if frame is None else frame
    dates = [d.date().isoformat() for d in frame.index[-days:]]
    return run_sandbox(code, TICKERS, frame, dates, **kwargs)


# ---------- the sandbox ----------

@pytest.mark.parametrize("name", sorted(TEMPLATES))
def test_every_template_runs_and_returns_valid_weights(name):
    response = run(TEMPLATES[name], days=2)
    for weights in response["targets"].values():
        assert all(w >= 0 for w in weights.values()) and sum(weights.values()) <= 1 + 1e-9
        assert set(weights) <= set(TICKERS)


def test_print_output_is_captured_and_lookback_reported():
    response = run(MOMENTUM)
    assert response["lookback"] == 30 and "best" in response["logs"]


@pytest.mark.parametrize("code, message, line", [
    ("def target_weights(context, data)\n    return {}", "Syntax error", 1),
    ("import os\ndef target_weights(context, data):\n    return {}", "Import of 'os'", 1),
    ("def target_weights(context, data):\n    return data.__class__", "not allowed", 2),
    ("def target_weights(context, data):\n    return data._prices", "Private attributes", 2),
    ("def target_weights(context, data):\n    open('x')\n    return {}", "NameError", 2),
    ("def target_weights(context, data):\n    return {'SPY': 0.8, 'TLT': 0.5}", "add up to 1.300", None),
    ("def target_weights(context, data):\n    return {'SPY': -0.1}", "long-only", None),
    ("def target_weights(context, data):\n    return {'XYZ': 0.1}", "not one of the strategy's assets", None),
    ("def target_weights(context, data):\n    x = 1 / 0\n    return {}", "ZeroDivisionError", 2),
    ("def nothing():\n    pass", "must define target_weights", None),
])
def test_mistakes_are_reported_clearly_with_a_line(code, message, line):
    with pytest.raises(StrategyCodeError) as caught:
        run(code)
    assert message in caught.value.detail
    if line is not None:
        assert caught.value.line == line


def test_runaway_code_is_stopped():
    code = "def target_weights(context, data):\n    while True:\n        pass"
    with pytest.raises(StrategyCodeError, match="longer than|CPU time"):
        run(code, timeout=2)


def test_a_day_never_sees_later_prices():
    # The answer for an early day must not change when later prices change.
    code = "def initialize(c):\n    c.lookback = 10\ndef target_weights(c, data):\n" \
           "    return {'SPY': min(1.0, data.current()['SPY'] / 1000)}"
    frame = prices()
    early = frame.index[-5].date().isoformat()
    a = run_sandbox(code, TICKERS, frame, [early])["targets"][early]
    shocked = frame.copy()
    shocked.iloc[-4:] *= 3.0
    b = run_sandbox(code, TICKERS, shocked, [early])["targets"][early]
    assert a == b


def test_batch_and_single_day_runs_agree():
    strategy = CodeStrategy("m", 1, MOMENTUM, 30)
    frame = prices()
    batch = strategy.targets_for(frame, frame.index[-3:])
    for stamp in frame.index[-3:]:
        single = strategy.target_weights(frame.loc[:stamp])
        pd.testing.assert_series_equal(batch[stamp.date().isoformat()], single, check_names=False)


# ---------- storage ----------

def test_versions_are_kept_and_pinned(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 's.db'}")
    assert store.save_code_strategy("mom", "momentum", MOMENTUM, 30, "first") == 1
    assert store.save_code_strategy("mom", "momentum", MOMENTUM, 30, "same code") == 1
    changed = MOMENTUM.replace("20)", "25)")
    assert store.save_code_strategy("mom", "momentum", changed, 30, "longer window") == 2
    assert get_strategy("user:mom@1", store).code == MOMENTUM
    assert get_strategy("user:mom@2", store).code == changed
    assert [v["version"] for v in store.code_strategy_versions("mom")] == [2, 1]
    with pytest.raises(ValueError):
        get_strategy("user:mom@9", store)


def test_a_version_2_database_is_migrated(tmp_path):
    from src.service import schema
    from tests.test_migrations import make_pre_alembic

    url = f"sqlite:///{tmp_path / 'v2.db'}"
    Store(url)
    make_pre_alembic(url, 2, drop=("strategy_versions", "code_strategies"))
    schema.upgrade(url)
    store = Store(url)
    assert store.save_code_strategy("mom", "", MOMENTUM, 30, "") == 1


# ---------- trading with a code strategy ----------

class FakeMarket:
    def __init__(self, frame):
        self.frame = frame

    def history(self, tickers, start, end):
        rows = self.frame.loc[pd.Timestamp(start):pd.Timestamp(end), list(tickers)]
        return PriceHistory(rows, rows * 1.01)


def test_a_code_strategy_backtest_reproduces_its_live_ledger(tmp_path):
    from datetime import datetime, timezone

    from src.service.backtest import run_backtest

    frame = prices(260)
    market = FakeMarket(frame)
    store = Store(f"sqlite:///{tmp_path / 't.db'}")
    store.save_code_strategy("mom", "", MOMENTUM, 30, "")
    store.create_portfolio("coded", PortfolioConfig("user:mom@1", tickers=tuple(TICKERS)))
    settings = Settings(database_url="unused", tickers=tuple(TICKERS), strategies=())
    days = frame.index[-12:]
    last = days[-1]
    backfill(store, settings, market, days[0].date(),
             now=datetime(last.year, last.month, last.day, 22, tzinfo=timezone.utc))
    live = [row["equity"] for row in store.equity_curve("coded")]
    assert len(live) == 12

    result = run_backtest(store.portfolio_config("coded"), days[0].date(), last.date(), store, market)
    assert [row["equity"] for row in result["curve"]] == pytest.approx(live, rel=1e-12)


# ---------- API ----------

@pytest.fixture
def client(tmp_path):
    from fastapi.testclient import TestClient

    from src.service.api import create_app

    store = Store(f"sqlite:///{tmp_path / 'api.db'}")
    settings = Settings(database_url="unused", tickers=tuple(TICKERS), api_token="secret")
    frame = prices(400)
    app = create_app(store, settings, FakeMarket(frame), research_root=str(tmp_path), ui_dir=str(tmp_path))
    return TestClient(app), store, frame


AUTH = {"Authorization": "Bearer secret"}


def test_api_saves_checks_and_uses_code_strategies(client, monkeypatch):
    import src.service.api as api_module

    http, store, frame = client
    last = frame.index[-1]
    monkeypatch.setattr(api_module, "last_finished_session", lambda now: last.date())
    assert http.post("/api/code-strategies", json={"name": "mom", "code": MOMENTUM, "tickers": TICKERS}
                     ).status_code == 401
    saved = http.post("/api/code-strategies", headers=AUTH,
                      json={"name": "mom", "description": "two best", "code": MOMENTUM, "tickers": TICKERS})
    assert saved.status_code == 201, saved.text
    assert saved.json()["reference"] == "user:mom@1" and saved.json()["lookback"] == 30

    broken = http.post("/api/code-strategies", headers=AUTH,
                       json={"name": "bad", "code": "def target_weights(c, d):\n    return 1/0", "tickers": TICKERS})
    assert broken.status_code == 422 and broken.json()["detail"]["line"] == 2

    check = http.post("/api/code-strategies/check", headers=AUTH,
                      json={"code": MOMENTUM, "tickers": TICKERS, "days": 3})
    assert check.status_code == 200, check.text
    assert len(check.json()["targets"]) == 3 and "best" in check.json()["logs"]

    library = http.get("/api/code-strategies/library").json()
    assert {"momentum", "data.history"} <= {f["name"] for f in library["functions"]}
    assert http.get("/api/code-strategies/mom").json()["versions"][0]["version"] == 1

    created = http.post("/api/portfolios", headers=AUTH,
                        json={"portfolio_id": "coded", "strategy": "user:mom@1", "tickers": TICKERS})
    assert created.status_code == 201, created.text
    catalogue = {s["name"]: s for s in http.get("/api/strategies").json()}
    assert catalogue["mom"]["kind"] == "code" and catalogue["mom"]["portfolios"] == ["coded"]

    backtest = http.post("/api/backtests", headers=AUTH, json={
        "strategy": "user:mom@1", "start": str(frame.index[-40].date()), "end": str(last.date()),
        "tickers": TICKERS})
    assert backtest.status_code == 201, backtest.text
    assert backtest.json()["summary"]["days"] == 40


def test_api_lists_providers_without_exposing_keys(client, monkeypatch):
    http, _, _ = client
    monkeypatch.setenv("FINNHUB_API_KEY", "secret-key-value")
    providers = {p["id"]: p for p in http.get("/api/providers").json()}
    assert providers["yahoo"]["status"] == "active"
    assert providers["finnhub"]["status"] == "configured"
    assert providers["alpaca"]["status"] == "not connected"
    assert "secret-key-value" not in http.get("/api/providers").text
    assert {"alpaca", "ibkr", "binance"} <= set(providers)


def test_portfolios_can_hold_any_large_cap(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'u.db'}")
    store.create_portfolio("tech", replace(PortfolioConfig("equal_weight"), tickers=("AAPL", "MSFT", "NVDA")))
    with pytest.raises(ValueError, match="Unknown tickers"):
        store.create_portfolio("bad", replace(PortfolioConfig("equal_weight"), tickers=("AAPL", "NOPE")))


def test_code_strategies_can_be_archived_and_deleted_unless_a_portfolio_trades_them(client, monkeypatch):
    import src.service.api as api_module

    http, store, frame = client
    monkeypatch.setattr(api_module, "last_finished_session", lambda now: frame.index[-1].date())
    for name in ("keep", "used"):
        assert http.post("/api/code-strategies", headers=AUTH,
                         json={"name": name, "code": MOMENTUM, "tickers": TICKERS}).status_code == 201
    assert http.post("/api/portfolios", headers=AUTH,
                     json={"portfolio_id": "p1", "strategy": "user:used@1", "tickers": TICKERS}).status_code == 201

    assert http.put("/api/code-strategies/keep/archived", json={"archived": True}).status_code == 401
    assert http.put("/api/code-strategies/keep/archived", headers=AUTH, json={"archived": True}).status_code == 200
    listed = {s["name"]: s for s in http.get("/api/strategies").json() if s["kind"] == "code"}
    assert listed["keep"]["archived"] and not listed["used"]["archived"]

    refused = http.delete("/api/code-strategies/used", headers=AUTH)
    assert refused.status_code == 409 and "p1" in refused.json()["detail"]
    assert http.delete("/api/code-strategies/keep", headers=AUTH).status_code == 204
    assert http.get("/api/code-strategies/keep").status_code == 404
    assert http.delete("/api/code-strategies/keep", headers=AUTH).status_code == 404
