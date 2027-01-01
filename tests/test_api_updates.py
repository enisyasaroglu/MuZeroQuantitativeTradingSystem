"""Changes through the API: an update touches only what it names, and only real numbers are saved."""

import threading
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from src.service.api import create_app
from src.service.config import AppSettings, PortfolioConfig, RiskLimits, Settings
from src.service.store import Store
from src.service.trade_plan import TradeRules

AUTH = {"Authorization": "Bearer secret"}
CAREFUL = RiskLimits(max_drawdown=0.08, stop_loss=0.1, target_volatility=0.1, class_limits={"equity": 0.6},
                     rebalance_frequency="monthly")


@pytest.fixture
def api(tmp_path):
    store = Store("sqlite://")
    store.create_portfolio("pf", PortfolioConfig("equal_weight", risk=CAREFUL))
    app = create_app(store, Settings(database_url="unused", api_token="secret"), research_root=str(tmp_path),
                     ui_dir=str(tmp_path))
    return TestClient(app, headers=AUTH, raise_server_exceptions=False), store


def test_a_risk_update_changes_only_the_limits_it_names(api):
    http, store = api
    update = {"risk": {"max_weight": 0.3, "stop_loss": None}, "reason": "cap the weight, drop the stop"}
    assert http.put("/api/portfolios/pf/risk", json=update).status_code == 200
    saved = store.portfolio_config("pf").risk
    assert saved == RiskLimits(**{**CAREFUL.__dict__, "max_weight": 0.3, "stop_loss": None})
    assert {c["field"] for c in store.changes("pf")} == {"portfolio", "risk.max_weight", "risk.stop_loss"}


def test_a_settings_update_changes_only_what_it_names(api):
    http, store = api
    before = store.save_app_settings(AppSettings(auto_trading=True, initial_cash=5_000, risk=CAREFUL))
    http.put("/api/settings", json={"check_minutes": 60})
    http.put("/api/settings", json={"risk": {"max_weight": 0.3}})
    after = store.app_settings()
    assert (after.auto_trading, after.initial_cash, after.check_minutes) == (True, 5_000, 60)
    assert after.risk == RiskLimits(**{**before.risk.__dict__, "max_weight": 0.3})


def test_a_trade_rules_update_changes_only_what_it_names(api):
    http, store = api
    store.save_trade_rules(TradeRules(max_leverage=3.0, daily_loss_limit=0.02))
    http.put("/api/trade-rules", json={"account_size": 20_000})
    assert store.trade_rules() == TradeRules(max_leverage=3.0, daily_loss_limit=0.02, account_size=20_000)


@pytest.mark.parametrize("path, body", [
    ("/api/portfolios/pf/risk", {"risk": {"max_drawdwon": 0.05}, "reason": "misspelt"}),
    ("/api/settings", {"auto_tradng": False}),
    ("/api/settings", {"risk": {"max_drawdwon": 0.05}}),
    ("/api/trade-rules", {"max_leverge": 2}),
])
def test_a_misspelt_field_is_refused_and_named(api, path, body):
    http, store = api
    response = http.put(path, json=body)
    assert response.status_code == 422 and store.portfolio_config("pf").risk == CAREFUL
    assert response.json()["detail"][0]["loc"][-1] in ("max_drawdwon", "auto_tradng", "max_leverge")


@pytest.mark.parametrize("number", ["Infinity", "-Infinity", "NaN", "1e999"])  # 1e999 is valid JSON, read as infinity
def test_numbers_that_are_not_finite_are_refused_and_nothing_is_saved(api, number):
    http, store = api
    bodies = {
        "/api/portfolios": '{"portfolio_id": "bad", "strategy": "equal_weight", "initial_cash": %s}',
        "/api/backtests": '{"strategy": "equal_weight", "start": "2024-01-01", "end": "2024-02-01", '
                          '"initial_cash": %s}',
        "/api/trades": '{"symbol": "SPY", "entry": 100, "stop": 95, "target": %s, "reason": "a test"}',
        "/api/presets/bad": '{"strategy": "momentum", "params": {"top_k": %s}}',
        "/api/settings": '{"risk": {"min_trade_value": %s}}',
    }
    for path, body in bodies.items():
        method = "PUT" if "presets" in path or "settings" in path else "POST"
        response = http.request(method, path, content=body % number, headers={"Content-Type": "application/json"})
        assert response.status_code == 422, path
        assert "finite" in response.json()["detail"][0]["msg"] or number == "-Infinity"
    assert store.portfolio("bad") is None and store.trades() == [] and store.list_presets() == []
    assert http.get("/api/portfolios").status_code == 200


def test_a_rename_and_a_risk_change_at_the_same_moment_both_survive(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    store.create_portfolio("pf", PortfolioConfig("equal_weight", risk=CAREFUL))
    failures = []

    def attempt(work):
        try:
            work()
        except Exception as exc:
            failures.append(exc)

    rename = threading.Thread(target=attempt, args=(lambda: store.rename_portfolio("pf", "New name"),))

    def tighter(now):  # the rename arrives while the new limit is being worked out
        rename.start()
        rename.join(0.3)
        return replace(now, max_drawdown=0.05)

    store.update_risk("pf", tighter, "tighter")
    rename.join()
    saved = store.portfolio_config("pf")
    assert (failures, saved.name, saved.risk.max_drawdown) == ([], "New name", 0.05)
