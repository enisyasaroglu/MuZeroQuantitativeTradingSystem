"""The Risk section: limit usage, scenarios on today's holdings, and the
cross-portfolio overview."""

import pandas as pd
import pytest

from src.service.config import PortfolioConfig, RiskLimits, Settings
from src.service.daily import backfill
from src.service.risk_overview import historical_scenarios, limit_usage, shock_scenarios, usage
from src.service.store import Store
from tests.test_service import TICKERS, FakeMarket, after_close, synthetic_prices


def test_usage_flags_warnings_and_breaches():
    assert usage("r", "x", 0.05, 0.15)["status"] == "ok"
    assert usage("r", "x", 0.12, 0.15)["status"] == "warn"      # 80% of the limit
    assert usage("r", "x", 0.15, 0.15)["status"] == "breach"
    assert usage("r", "x", -0.02, 0.04)["usage"] == 0.0         # a gain uses none of a loss limit
    assert usage("r", "x", 0.1, None) is None                    # rule switched off
    # Allocation limits are enforced before each trade: being at one is normal, drifting past it is not.
    assert usage("max_gross_exposure", "x", 1.0, 1.0, "allocation")["status"] == "ok"
    assert usage("max_weight", "x", 0.39, 0.40, "allocation")["status"] == "ok"
    assert usage("max_weight", "x", 0.42, 0.40, "allocation")["status"] == "breach"


def test_limit_usage_covers_every_active_rule():
    config = PortfolioConfig(strategy="equal_weight", tickers=TICKERS,
                             risk=RiskLimits(class_limits={"equity": 0.6}, target_volatility=0.1))
    rows = {r["rule"] + r["label"]: r for r in limit_usage(
        config, drawdown=0.03, day_return=-0.01, weights={"SPY": 0.35, "EFA": 0.3, "IEF": 0.2},
        expected_volatility=0.12)}
    assert rows["max_weightLargest position"]["value"] == 0.35
    assert rows["max_gross_exposureGross exposure"]["value"] == pytest.approx(0.85)
    assert rows["class_limitEquity exposure"]["status"] == "breach"           # 65% against a 60% cap
    assert rows["target_volatilityExpected volatility"]["status"] == "breach"  # 12% against 10%
    assert rows["max_daily_lossLatest day's loss"]["value"] == pytest.approx(0.01)


def test_shocks_apply_by_asset_class():
    results = {s["name"]: s["return"] for s in shock_scenarios({"SPY": 0.5, "IEF": 0.3, "GLD": 0.2})}
    assert results["Equity crash"] == pytest.approx(-0.10)
    assert results["Stocks and bonds fall together"] == pytest.approx(-0.5 * 0.2 - 0.3 * 0.12)
    assert results["Gold slump"] == pytest.approx(-0.03)
    assert shock_scenarios({}) and all(s["return"] == 0 for s in shock_scenarios({}))


def test_crises_replay_todays_holdings_where_prices_exist():
    index = pd.bdate_range("2020-02-03", "2020-04-30")
    prices = pd.DataFrame({"SPY": 100.0, "TLT": 100.0}, index=index)
    prices.loc["2020-03-23":, "SPY"] = 70.0   # -30% by the end of the COVID window
    prices.loc["2020-03-23":, "TLT"] = 110.0  # +10%
    found = {s["name"]: s for s in historical_scenarios({"SPY": 0.6, "TLT": 0.4}, prices)}
    covid = found["COVID-19 crash"]
    assert covid["return"] == pytest.approx(0.6 * -0.3 + 0.4 * 0.1)
    assert covid["worst_holding"] == {"symbol": "SPY", "return": pytest.approx(-0.3)}
    assert found["Global financial crisis"]["return"] is None  # no 2008 prices


def test_api_overview_after_a_crash(tmp_path):
    from fastapi.testclient import TestClient

    from src.service.api import create_app

    settings = Settings(database_url=f"sqlite:///{tmp_path / 'trading.db'}", tickers=TICKERS,
                        strategies=("equal_weight", "momentum_top3"))
    market = FakeMarket(synthetic_prices(420, crash_at=400))
    store = Store(settings.database_url)
    backfill(store, settings, market, market.full.close.index[330].date(),
             now=after_close(market.full.close.index[-1].date()))
    body = TestClient(create_app(store, settings, market, research_root=str(tmp_path),
                                 ui_dir=str(tmp_path))).get("/api/risk").json()
    by_id = {p["portfolio_id"]: p for p in body["portfolios"]}
    assert set(by_id) == {"equal_weight", "momentum_top3", "momentum_managed"}
    assert by_id["equal_weight"]["kill_switch"] and by_id["equal_weight"]["status"] == "breach"
    assert body["totals"]["kill_switches"] >= 1 and body["totals"]["portfolios"] == 3
    assert by_id["equal_weight"]["weights"] == {}  # in cash since the kill switch
    assert all(s["return"] == 0 for s in by_id["equal_weight"]["scenarios"])
    holding = [p for p in body["portfolios"] if p["weights"]]
    for p in holding:
        assert {s["kind"] for s in p["scenarios"]} == {"shock", "history"}
    dates = [e["date"] for e in body["events"]]
    assert dates == sorted(dates, reverse=True) and any(e["rule"] == "max_drawdown" for e in body["events"])
