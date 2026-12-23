"""Trade planner: position size from risk, and the rule checks (src/service/trade_plan.py)."""

from datetime import date

import pytest

from src.service.trade_plan import PlanRequest, TradeRules, journal_stats, plan_trade, trade_pnl

RULES = TradeRules(account_size=10_000, risk_per_trade=0.01, max_position=0.25, max_leverage=2,
                   max_trades_per_week=3, daily_loss_limit=0.03, big_win=0.05, cooldown_days=3,
                   min_reward_risk=1.5)
TODAY = date(2026, 12, 9)  # a Wednesday


def status(plan, rule):
    return next(c.status for c in plan.checks if c.rule == rule)


def trade(opened_on, closed_on=None, pnl=None, risk_amount=100.0, verdict="ok"):
    return {"opened_on": opened_on, "closed_on": closed_on, "pnl": pnl, "risk_amount": risk_amount,
            "verdict": verdict}


def test_size_comes_from_the_risk_and_the_stop_distance():
    plan = plan_trade(PlanRequest("SPY", "long", entry=100, stop=95, target=110), RULES, [], TODAY)
    # 1% of 10,000 = 100 at risk; 5 per share to the stop -> 20 shares, a 2,000 position
    assert plan.units == pytest.approx(20)
    assert plan.position_value == pytest.approx(2_000)
    assert plan.risk_amount == pytest.approx(100)
    assert plan.stop_distance == pytest.approx(0.05)
    assert plan.reward_risk == pytest.approx(2)
    assert plan.verdict == "ok"


def test_leverage_changes_the_margin_not_the_size():
    plain = plan_trade(PlanRequest("XPT", "long", 2300, 2250, 2400), RULES, [], TODAY)
    geared = plan_trade(PlanRequest("XPT", "long", 2300, 2250, 2400, leverage=2), RULES, [], TODAY)
    assert geared.units == pytest.approx(plain.units)
    assert geared.margin == pytest.approx(plain.margin / 2)


def test_a_short_trade_needs_its_stop_above_the_entry():
    plan = plan_trade(PlanRequest("QQQ", "short", entry=100, stop=104, target=90), RULES, [], TODAY)
    assert plan.units == pytest.approx(25)
    with pytest.raises(ValueError, match="above the entry"):
        plan_trade(PlanRequest("QQQ", "short", entry=100, stop=96), RULES, [], TODAY)
    with pytest.raises(ValueError, match="below the entry"):
        plan_trade(PlanRequest("QQQ", "long", entry=100, stop=101), RULES, [], TODAY)


def test_a_tight_stop_is_capped_by_the_largest_position():
    plan = plan_trade(PlanRequest("SPY", "long", entry=100, stop=99.5, target=101), RULES, [], TODAY)
    # risk alone would buy 200 shares (20,000); the cap is 25% = 2,500 -> 25 shares
    assert plan.position_value == pytest.approx(2_500)
    assert plan.risk_amount == pytest.approx(12.5)
    assert status(plan, "max_position") == "warn"


def test_the_29_december_platinum_trade_is_blocked():
    # x10 leverage with about 25,000 of margin: the trade from the eToro review
    plan = plan_trade(PlanRequest("PLATINUM", "long", 2338.5, 2245.4, 2400, leverage=10, risk_per_trade=0.4),
                      RULES, [], TODAY)
    assert status(plan, "max_leverage") == "block"
    assert status(plan, "risk_per_trade") == "block"
    assert plan.verdict == "block"


def test_too_many_trades_this_week_is_blocked_but_last_week_does_not_count():
    week = [trade("2026-12-07"), trade("2026-12-08"), trade("2026-12-09")]
    assert status(plan_trade(PlanRequest("SPY", "long", 100, 95, 110), RULES, week, TODAY),
                  "trades_per_week") == "block"
    last_week = [trade("2026-12-04"), trade("2026-12-05"), trade("2026-12-06")]
    assert status(plan_trade(PlanRequest("SPY", "long", 100, 95, 110), RULES, last_week, TODAY),
                  "trades_per_week") == "ok"


def test_losing_the_daily_limit_stops_trading_for_the_day():
    journal = [trade("2026-12-01", "2026-12-09", -350.0)]
    plan = plan_trade(PlanRequest("SPY", "long", 100, 95, 110), RULES, journal, TODAY)
    assert status(plan, "daily_loss") == "block"
    yesterday = [trade("2026-12-01", "2026-12-08", -350.0)]
    assert status(plan_trade(PlanRequest("SPY", "long", 100, 95, 110), RULES, yesterday, TODAY),
                  "daily_loss") == "ok"


def test_a_big_win_halves_the_risk_for_the_cooling_off_days():
    journal = [trade("2026-12-01", "2026-12-08", 600.0)]  # 6% of the account
    plan = plan_trade(PlanRequest("SPY", "long", 100, 95, 110), RULES, journal, TODAY)
    assert status(plan, "cooling_off") == "warn"
    assert plan.risk_amount == pytest.approx(50)
    later = plan_trade(PlanRequest("SPY", "long", 100, 95, 110), RULES, journal, date(2026, 12, 12))
    assert all(c.rule != "cooling_off" for c in later.checks)


def test_a_missing_or_small_target_is_a_warning():
    no_target = plan_trade(PlanRequest("SPY", "long", 100, 95), RULES, [], TODAY)
    small = plan_trade(PlanRequest("SPY", "long", 100, 95, 104), RULES, [], TODAY)
    assert status(no_target, "reward_risk") == "warn" and no_target.verdict == "warn"
    assert status(small, "reward_risk") == "warn"


def test_rules_are_validated():
    with pytest.raises(ValueError):
        TradeRules(risk_per_trade=0).validate()
    with pytest.raises(ValueError):
        TradeRules(max_leverage=0.5).validate()
    assert TradeRules.from_dict({**RULES.to_dict(), "unknown": 1}) == RULES


def test_profit_and_the_journal_statistics():
    assert trade_pnl("long", 100, 110, 20, fees=2) == pytest.approx(198)
    assert trade_pnl("short", 100, 110, 20) == pytest.approx(-200)
    journal = [trade("2026-12-01", "2026-12-02", 200.0), trade("2026-12-02", "2026-12-03", -100.0),
               trade("2026-12-03", "2026-12-04", 50.0, verdict="block"), trade("2026-12-08")]
    stats = journal_stats(journal)
    assert stats["closed"] == 3 and stats["open"] == 1
    assert stats["win_rate"] == pytest.approx(2 / 3)
    assert stats["payoff"] == pytest.approx(125 / 100)
    assert stats["avg_r"] == pytest.approx((2 - 1 + 0.5) / 3)
    assert stats["total_pnl"] == pytest.approx(150)
    assert stats["rule_breaks"] == 1
    assert journal_stats([])["win_rate"] is None


def test_the_trade_journal_api(tmp_path):
    from datetime import timedelta

    from fastapi.testclient import TestClient

    from src.service.api import create_app
    from src.service.config import Settings
    from src.service.store import Store

    settings = Settings(database_url=f"sqlite:///{tmp_path / 'trading.db'}", api_token="secret")
    store = Store(settings.database_url)
    client = TestClient(create_app(store, settings, research_root=str(tmp_path), ui_dir=str(tmp_path)))
    auth = {"Authorization": "Bearer secret"}

    assert client.get("/api/trade-rules").json()["risk_per_trade"] == 0.01
    assert client.put("/api/trade-rules", json={"account_size": 20_000}).status_code == 401
    assert client.put("/api/trade-rules", json={"risk_per_trade": 0}, headers=auth).status_code == 422
    rules = client.put("/api/trade-rules", json={"account_size": 20_000, "max_position": 0.25}, headers=auth).json()
    assert rules["account_size"] == 20_000

    plan = client.post("/api/trades/plan", json={"symbol": "spy", "entry": 100, "stop": 95, "target": 112}).json()
    assert plan["units"] == pytest.approx(40) and plan["verdict"] == "ok"
    assert client.post("/api/trades/plan", json={"symbol": "SPY", "entry": 100, "stop": 101}).status_code == 422

    trade = {"symbol": "spy", "entry": 100, "stop": 95, "target": 112, "reason": "pullback in an uptrend"}
    assert client.post("/api/trades", json=trade).status_code == 401
    created = client.post("/api/trades", json=trade, headers=auth)
    assert created.status_code == 201
    record = created.json()
    assert record["symbol"] == "SPY" and record["verdict"] == "ok" and record["checks"]

    opened = date.fromisoformat(record["opened_on"])
    early = {"exit_price": 110, "closed_on": (opened - timedelta(days=1)).isoformat()}
    assert client.post(f"/api/trades/{record['id']}/close", json=early, headers=auth).status_code == 422
    closed = client.post(f"/api/trades/{record['id']}/close", json={"exit_price": 110, "fees": 4}, headers=auth)
    assert closed.json()["pnl"] == pytest.approx(396)
    assert client.post(f"/api/trades/{record['id']}/close", json={"exit_price": 111}, headers=auth).status_code == 409

    journal = client.get("/api/trades").json()
    assert journal["stats"]["closed"] == 1 and journal["stats"]["total_pnl"] == pytest.approx(396)
    assert client.delete(f"/api/trades/{record['id']}", headers=auth).status_code == 204
    assert client.delete(f"/api/trades/{record['id']}", headers=auth).status_code == 404
    assert client.get("/api/trades").json()["trades"] == []
