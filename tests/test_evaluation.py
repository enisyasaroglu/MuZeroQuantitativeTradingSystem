"""Strategy evaluation: identical conditions for every strategy, the analyses,
reproducibility, and the API and command line around them. Synthetic data."""

import json
import time
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from src.service.backtest import run_backtest
from src.service.config import PortfolioConfig, RiskLimits, Settings
from src.service.evaluation import (STRATEGY_ONLY, EvaluationSpec, StrategySpec, calendar_windows, evaluate,
                                    prepare, regime_labels, report_markdown, trial_key, trials_tried, variants)
from src.service.store import Store
from src.service.strategies import BUILT_IN, Param
from tests.test_service import TICKERS, FakeMarket, synthetic_prices

DAYS = synthetic_prices(700).close.index


def spec(**changes):
    base = EvaluationSpec(strategies=(StrategySpec("equal_weight"), StrategySpec("momentum", {"k": 2})),
                          start=DAYS[320].date(), end=DAYS[-1].date(), tickers=TICKERS, window_months=3,
                          train_months=6, cost_multipliers=(0.0, 2.0), bootstrap_samples=300)
    return replace(base, **changes)


@pytest.fixture(scope="module")
def market():
    return FakeMarket(synthetic_prices(700))


@pytest.fixture(scope="module")
def result(market, tmp_path_factory):
    store = Store(f"sqlite:///{tmp_path_factory.mktemp('ev') / 'trading.db'}")
    return evaluate(spec(), store, market), store


def test_requests_are_checked_and_pinned():
    pinned = prepare(spec())
    assert [s.label for s in pinned.strategies] == ["equal_weight", "momentum (k 2, window 126)"]
    assert pinned.strategies[1].params == {"k": 2, "window": 126}
    assert pinned.cost_multipliers == (0.0, 1.0, 2.0)  # 1x is always run
    with pytest.raises(ValueError, match="labelled"):
        prepare(spec(strategies=(StrategySpec("momentum"), StrategySpec("momentum"))))
    with pytest.raises(ValueError, match="between"):
        prepare(spec(strategies=(StrategySpec("momentum", {"k": 50}),)))
    with pytest.raises(ValueError, match="end must be after"):
        prepare(spec(end=DAYS[300].date()))
    with pytest.raises(ValueError, match="between 1 and"):
        prepare(spec(strategies=tuple(StrategySpec("momentum", {"k": k}) for k in range(1, 10))))


def test_variants_stay_in_range_and_respect_rules():
    found = variants(StrategySpec("ma_crossover", {"fast": 50, "slow": 60}))
    assert found and all(v["fast"] < v["slow"] for v in found)
    assert all(5 <= v["fast"] <= 100 and 20 <= v["slow"] <= 300 for v in found)
    assert variants(StrategySpec("equal_weight", {})) == []


def test_every_strategy_runs_on_the_same_days_with_the_same_money(result):
    report, _ = result
    first, last = report["provenance"]["first_day"], report["provenance"]["last_day"]
    assert first == DAYS[320].date().isoformat() and last == DAYS[-1].date().isoformat()
    curves = pd.DataFrame(report["curves"])
    assert curves["date"].iloc[0] == first and curves["date"].iloc[-1] == last
    assert {"equal_weight", "momentum (k 2, window 126)", "SPY"} <= set(curves.columns)
    assert report["spec"]["risk"] == STRATEGY_ONLY.__dict__


def test_the_summary_matches_a_plain_backtest(result):
    report, store = result
    pinned = prepare(spec())
    config = pinned.config(pinned.strategies[1])
    backtest = run_backtest(config, pinned.start, pinned.end, store)  # prices are cached by now
    row = report["summary"][1]
    assert row["total_return"] == pytest.approx(backtest["summary"]["total_return"], rel=1e-12)
    assert row["sharpe"] == pytest.approx(backtest["summary"]["sharpe"], rel=1e-12)


def test_costs_scale_and_zero_costs_pay_nothing(result):
    report, _ = result
    rows = {(c["label"], c["multiplier"]): c for c in report["costs"]}
    for label in ("equal_weight", "momentum (k 2, window 126)"):
        assert rows[(label, 0.0)]["costs_paid"] == 0
        assert rows[(label, 0.0)]["total_return"] >= rows[(label, 1.0)]["total_return"]
        assert rows[(label, 2.0)]["costs_paid"] > rows[(label, 1.0)]["costs_paid"] > 0
    one_x = next(r for r in report["summary"] if r["label"] == "equal_weight")
    assert rows[("equal_weight", 1.0)]["total_return"] == pytest.approx(one_x["total_return"])


def test_bootstrap_intervals_contain_the_estimate(result):
    report, _ = result
    for row in report["summary"]:
        low, high = row["sharpe_ci"]
        assert low <= row["sharpe"] <= high


def test_the_same_request_gives_the_same_report(result, market):
    report, store = result
    again = evaluate(spec(), store, market)
    for key in ("summary", "rolling", "walk_forward", "regimes", "stress", "costs", "sensitivity", "curves"):
        assert again[key] == report[key], key
    assert again["provenance"]["data_sha256"] == report["provenance"]["data_sha256"]


def test_rolling_and_walk_forward_windows(result):
    report, _ = result
    windows = report["rolling"]["windows"]
    assert len(windows) >= 4 and all(a["end"] < b["start"] for a, b in zip(windows, windows[1:]))
    wf = report["walk_forward"]
    assert [w["label"] for w in wf] == ["momentum (k 2, window 126)"]  # equal weight has no settings
    candidates = [{"k": 2, "window": 126}] + variants(StrategySpec("momentum", {"k": 2, "window": 126}))
    first_test = pd.Timestamp(report["provenance"]["first_day"]) + pd.DateOffset(months=6)
    assert pd.Timestamp(wf[0]["first_test_day"]) >= first_test  # never tested on its training data
    assert all(w["chosen"] in candidates for w in wf[0]["windows"])


def test_sensitivity_varies_one_setting_at_a_time(result):
    report, _ = result
    by_setting = {s["setting"]: s for s in report["sensitivity"]}
    assert set(by_setting) == {"k", "window"}
    assert [p["value"] for p in by_setting["k"]["points"] if p["chosen"]] == [2]
    assert len(by_setting["window"]["points"]) >= 3


def test_regimes_only_use_the_previous_close():
    index = pd.bdate_range("2020-01-01", periods=600)
    spy = pd.Series(np.linspace(100, 200, 600), index=index)
    spy.iloc[500:] = 50.0  # a crash on day 500
    labels = regime_labels(spy, index)
    assert labels["trend"].iloc[400] == "uptrend"
    assert labels["trend"].iloc[500] == "uptrend"   # the crash is not known until the next day
    assert labels["trend"].iloc[501] == "downtrend"
    assert labels["trend"].iloc[:200].isna().all()  # no 200-day average yet


def test_calendar_windows_skip_short_ones():
    index = pd.bdate_range("2024-01-01", "2024-07-15")
    windows = calendar_windows(index, 3)
    assert [w[0].month for w in windows] == [1, 4]  # July has only 11 days


def test_a_kill_switch_is_reported(tmp_path):
    crash = synthetic_prices(700, crash_at=500)
    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    report = evaluate(spec(risk=RiskLimits(), sensitivity=False, cost_multipliers=(1.0,)), store, FakeMarket(crash))
    engaged = [r for r in report["summary"] if r.get("kill_switch_on")]
    assert engaged and any("kill switch" in w for w in report["warnings"])
    free = evaluate(spec(sensitivity=False, cost_multipliers=(1.0,)), store, FakeMarket(crash))
    assert not any(r.get("kill_switch_on") for r in free["summary"])


def test_the_markdown_report_has_every_section(result):
    text = report_markdown(result[0], "Test")
    for heading in ("# Test", "## Read this first", "## Summary", "## Rolling 3-month windows", "## Walk-forward",
                    "## Regimes: trend", "## Monte Carlo: possible futures", "### 5 years",
                    "## Kelly: how much to bet", "## Costs",
                    "## Sensitivity to settings"):
        assert heading in text


@pytest.fixture
def client(tmp_path, market):
    from fastapi.testclient import TestClient

    from src.service.api import create_app

    settings = Settings(database_url=f"sqlite:///{tmp_path / 'trading.db'}", tickers=TICKERS,
                        strategies=("equal_weight",), api_token="secret")
    store = Store(settings.database_url)
    return TestClient(create_app(store, settings, market, research_root=str(tmp_path), ui_dir=str(tmp_path))), store


AUTH = {"Authorization": "Bearer secret"}


def test_api_runs_evaluations_in_the_background(client):
    api, store = client
    body = {"name": "two strategies", "strategies": [{"strategy": "equal_weight"}, {"strategy": "trend_filter"}],
            "start": str(DAYS[320].date()), "end": str(DAYS[-1].date()), "window_months": 3, "train_months": 6,
            "cost_multipliers": [1.0], "sensitivity": False}
    assert api.post("/api/evaluations", json=body).status_code == 401
    assert api.post("/api/evaluations", json={**body, "strategies": [{"strategy": "nope"}]},
                    headers=AUTH).status_code == 422
    started = api.post("/api/evaluations", json=body, headers=AUTH)
    assert started.status_code == 202 and started.json()["status"] == "running"
    evaluation_id = started.json()["id"]
    for _ in range(300):
        found = api.get(f"/api/evaluations/{evaluation_id}").json()
        if found["status"] != "running":
            break
        time.sleep(0.1)
    assert found["status"] == "completed", found["message"]
    assert [r["label"] for r in found["report"]["summary"]][:2] == ["equal_weight", "trend_filter (window 200)"]
    assert api.get("/api/evaluations").json()[0]["id"] == evaluation_id
    markdown = api.get(f"/api/evaluations/{evaluation_id}/report.md")
    assert markdown.status_code == 200 and "## Summary" in markdown.text
    assert api.get("/api/evaluations/999").status_code == 404


def test_one_evaluation_at_a_time_and_interrupted_ones_fail(client, tmp_path, market):
    from src.service.api import create_app

    api, store = client
    stuck = store.create_evaluation("stuck", {"strategies": []})
    body = {"strategies": [{"strategy": "equal_weight"}], "start": str(DAYS[320].date()),
            "end": str(DAYS[-1].date())}
    assert api.post("/api/evaluations", json=body, headers=AUTH).status_code == 409
    create_app(store, Settings(database_url="sqlite://", tickers=TICKERS), market,
               research_root=str(tmp_path), ui_dir=str(tmp_path))  # a restart
    assert store.get_evaluation(stuck)["status"] == "failed"


def test_the_command_line_writes_both_reports(tmp_path, market):
    from src.service.__main__ import run_evaluation_file

    path = tmp_path / "etf_check.json"
    path.write_text(json.dumps(spec(sensitivity=False, cost_multipliers=(1.0,)).to_dict()))
    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    assert run_evaluation_file(store, market, str(path), str(tmp_path / "out")) == 0
    report = json.loads((tmp_path / "out" / "etf_check.report.json").read_text())
    assert report["spec"]["strategies"][1]["params"] == {"k": 2, "window": 126}
    assert "# Etf check" in (tmp_path / "out" / "etf_check.report.md").read_text()


# ---------- honest evaluation: risk-free rate, trials, snapshots ----------

def flat_rate(percent):
    """A FRED fetcher that returns a constant T-bill rate."""
    def fetch(series_id, start, end):
        assert series_id == "DTB3"
        return pd.Series(percent, index=pd.bdate_range(start, end))
    return fetch


def test_sharpe_is_measured_over_the_t_bill_rate(market, tmp_path):
    from src.service.evaluation import RISK_FREE_SERIES  # noqa: F401  (re-exported for callers)

    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    quick = spec(sensitivity=False, cost_multipliers=(1.0,))
    zero = evaluate(quick, store, market)
    paid = evaluate(quick, store, market, risk_free=flat_rate(5.0))
    for a, b in zip(zero["summary"], paid["summary"]):
        if b["strategy"] != "benchmark":
            assert b["total_return"] > a["total_return"]  # idle cash earns the 5%...
        assert b["sharpe"] < a["sharpe"]                  # ...and Sharpe is measured over it
    assert paid["provenance"]["risk_free_average"] == pytest.approx(0.05, rel=1e-6)
    assert any("0%" in w for w in zero["warnings"]) and not any("0%" in w for w in paid["warnings"])


def test_a_failing_rate_source_falls_back_to_zero_with_a_warning(market, tmp_path):
    def broken(*_):
        raise OSError("offline")
    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    report = evaluate(spec(sensitivity=False, cost_multipliers=(1.0,)), store, market, risk_free=broken)
    assert report["provenance"]["risk_free"] == "zero"
    assert any("could not be loaded" in w for w in report["warnings"])


def test_deflated_sharpe_falls_as_more_strategies_are_tried():
    from src.service.evaluation import deflated_sharpe

    rng = np.random.default_rng(1)
    z = rng.normal(size=750)
    skilled = 0.0008 + 0.01 * (z - z.mean()) / z.std(ddof=1)  # Sharpe exactly 1.27, three years
    one, many = deflated_sharpe(skilled, 1), deflated_sharpe(skilled, 200)
    assert one["expected_max_sharpe"] == 0.0 and many["expected_max_sharpe"] > 1.0
    assert one["probability"] > 0.95 > many["probability"]
    noise = rng.normal(0.0, 0.01, 750)
    assert deflated_sharpe(noise, 50)["probability"] < 0.5
    assert deflated_sharpe(np.zeros(100), 5)["probability"] is None  # no variation: undefined


def test_trials_count_every_configuration_ever_tested(result, market, tmp_path):
    report, _ = result
    tried = 2 + len(variants(StrategySpec("momentum", {"k": 2, "window": 126})))  # equal weight, momentum + variants
    assert report["provenance"]["trials"] == tried
    assert all(r["deflated_sharpe"]["trials"] == tried for r in report["summary"] if r["strategy"] != "benchmark")

    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    quick = spec(sensitivity=False, cost_multipliers=(1.0,))
    earlier = store.create_evaluation("earlier", prepare(spec(strategies=(StrategySpec("trend_filter"),),
                                                              sensitivity=False)).to_dict())
    store.update_evaluation(earlier, status="completed")
    store.create_evaluation("failed", prepare(spec(strategies=(StrategySpec("reversal"),),
                                                   sensitivity=False)).to_dict())  # never completed: not a trial
    store.create_evaluation("unfinished", {"strategies": [{"strategy": "momentum", "params": {}}]})
    first = evaluate(quick, store, market)["provenance"]["trials"]
    assert first == 3  # the earlier evaluation's trend filter counts too
    store.update_evaluation(store.create_evaluation("same again", prepare(quick).to_dict()), status="completed")
    assert evaluate(quick, store, market)["provenance"]["trials"] == first  # repeating is not a new trial


def test_trials_stay_counted_when_a_strategy_gains_a_setting(tmp_path, monkeypatch):
    momentum = BUILT_IN["momentum"]
    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    request = prepare(spec())  # with the settings variants
    store.update_evaluation(store.create_evaluation("old", request.to_dict()), status="completed")
    store.save_backtest("old", PortfolioConfig("momentum", tickers=TICKERS, strategy_params={"k": 1, "window": 60}),
                        "2024-01-01", "2025-01-01", {}, {})
    before = trials_tried(store, [])
    assert before == 3 + len(variants(request.strategies[1]))

    monkeypatch.setattr(momentum, "PARAMS", {**momentum.PARAMS, "skip": Param("Days skipped", 21, 0, 60)})
    assert any(v["skip"] != 21 for v in variants(prepare(spec()).strategies[1]))
    assert trials_tried(store, []) == before  # nothing lost, and variants of the new setting were never run
    # The same settings run again, with the new one at its default, are not new trials.
    again = prepare(spec()).strategies[1]
    assert trials_tried(store, [trial_key("momentum", again.params, TICKERS),
                                trial_key("momentum", {"k": 1, "window": 60, "skip": 21}, TICKERS)]) == before


def test_a_strategy_and_its_shortcut_name_are_one_trial(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    for name, params in (("momentum_top3", {}), ("momentum", {"k": 3})):
        store.save_backtest(name, PortfolioConfig(name, tickers=TICKERS, strategy_params=params),
                            "2024-01-01", "2025-01-01", {}, {})
    assert trials_tried(store, []) == 1


def test_a_snapshot_reruns_on_exactly_the_same_data(market, tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    quick = spec(cost_multipliers=(1.0,))
    report = evaluate(quick, store, market, risk_free=flat_rate(3.0))
    snapshot = report["provenance"]["snapshot"]
    other = Store(f"sqlite:///{tmp_path / 'empty.db'}")  # no cached prices, no market data, no rate source
    again = evaluate(quick, other, None, snapshot=snapshot)
    for key in ("summary", "rolling", "walk_forward", "regimes", "stress", "costs", "sensitivity", "curves"):
        if key == "summary":  # trials differ: the empty database has no earlier evaluations
            strip = [{k: v for k, v in r.items() if k != "deflated_sharpe"} for r in again[key]]
            assert strip == [{k: v for k, v in r.items() if k != "deflated_sharpe"} for r in report[key]]
        else:
            assert again[key] == report[key], key
    assert again["provenance"]["data_sha256"] == report["provenance"]["data_sha256"]


def test_api_reruns_an_evaluation_on_its_snapshot(client):
    api, store = client
    body = {"name": "base", "strategies": [{"strategy": "equal_weight"}], "start": str(DAYS[320].date()),
            "end": str(DAYS[-1].date()), "cost_multipliers": [1.0], "sensitivity": False}

    def finish(evaluation_id):
        for _ in range(300):
            found = api.get(f"/api/evaluations/{evaluation_id}").json()
            if found["status"] != "running":
                return found
            time.sleep(0.1)

    first = finish(api.post("/api/evaluations", json=body, headers=AUTH).json()["id"])
    assert first["status"] == "completed", first["message"]
    assert api.post(f"/api/evaluations/{first['id']}/rerun").status_code == 401
    rerun = api.post(f"/api/evaluations/{first['id']}/rerun", headers=AUTH)
    assert rerun.status_code == 202 and rerun.json()["name"] == f"base (rerun of #{first['id']})"
    second = finish(rerun.json()["id"])
    assert second["report"]["provenance"]["snapshot"] == first["report"]["provenance"]["snapshot"]
    assert second["report"]["summary"][0]["sharpe"] == first["report"]["summary"][0]["sharpe"]
    assert api.post("/api/evaluations/999/rerun", headers=AUTH).status_code == 404


def test_an_evaluation_can_rebalance_monthly_without_portfolio_rules():
    from src.service.api import EvaluationBody

    settings = Settings(database_url="sqlite://", tickers=TICKERS)
    base = {"strategies": [{"strategy": "momentum"}], "start": "2024-01-02", "end": "2025-01-02"}
    assert EvaluationBody(**base).spec(settings).risk == STRATEGY_ONLY
    monthly = EvaluationBody(**base, rebalance_frequency="monthly").spec(settings).risk
    assert monthly.rebalance_frequency == "monthly" and monthly.max_drawdown == STRATEGY_ONLY.max_drawdown


def test_monte_carlo_futures_are_paired_and_add_up():
    from src.service.evaluation import monte_carlo

    rng = np.random.default_rng(3)
    spy = rng.normal(0.0004, 0.01, 1500)
    series = {"steady": np.full(1500, 0.0003), "same as SPY": spy.copy(), "SPY minus a bit": spy - 0.0002, "SPY": spy}
    mc = monte_carlo(series, paths=400, block=20, seed=0)
    one, five = mc["horizons"]["1 year"], mc["horizons"]["5 years"]
    steady = five["steady"]
    assert steady["p_loss"] == 0 and steady["max_drawdown"]["5"] == 0
    assert steady["annual_return"]["50"] == pytest.approx(1.0003 ** 252 - 1)
    # paired: every future uses the same days for every series
    assert five["same as SPY"]["p_behind_benchmark"] == 0 and five["SPY minus a bit"]["p_behind_benchmark"] == 1
    assert "p_behind_benchmark" not in five["SPY"]
    q = one["SPY"]["annual_return"]
    assert q["5"] <= q["25"] <= q["50"] <= q["75"] <= q["95"]
    assert 0 <= five["SPY"]["p_drawdown_20"] <= 1
    assert five["SPY"]["max_drawdown"]["5"] <= five["SPY"]["max_drawdown"]["50"]
    fan = mc["fan"]
    assert len(fan["months"]) == len(fan["series"]["SPY"]["50"]) and fan["months"][-1] == 60
    assert monte_carlo(series, paths=400, block=20, seed=0) == mc  # reproducible


def test_kelly_bets_the_edge_over_the_variance_and_nothing_without_a_clear_edge():
    from src.service.evaluation import kelly, kelly_report

    rng = np.random.default_rng(3)
    noise = rng.normal(0, 0.01, 2500)
    noise = (noise - noise.mean()) / noise.std(ddof=1) * 0.01
    clear, weak = noise + 0.0010, noise + 0.0001
    assert kelly(clear) == pytest.approx(10) and kelly(np.zeros(100)) == 0

    # The full bet is the one that would have grown the money fastest.
    growth = {f: np.log1p(f * clear).sum() for f in (5, 10, 15)}
    assert max(growth, key=growth.get) == 10

    rf = np.full(2500, 0.0001)
    report = kelly_report({"clear": clear, "weak": weak, "losing": -clear}, rf, samples=300, block=20, seed=0)
    assert report["clear"]["ci"][0] < 10 < report["clear"]["ci"][1] and report["clear"]["cautious"] == 1  # capped
    assert report["weak"]["full"] > 0 and report["weak"]["cautious"] == 0
    assert report["losing"]["cautious"] == 0 and report["losing"]["at_full"] is None
    crash = np.append(clear, -0.5)  # a bet above 2x loses everything that day, never more
    assert kelly_report({"x": crash}, np.append(rf, 0), 200, 20, 0)["x"]["at_full"]["max_drawdown"] == -1


def test_an_evaluation_includes_monte_carlo_unless_switched_off(result):
    report = result[0]
    mc = report["monte_carlo"]
    assert set(mc["horizons"]) == {"1 year", "3 years", "5 years"} and mc["paths"] >= 200
    labels = [s["label"] for s in report["summary"] if s["strategy"] != "benchmark"]
    assert all(label in mc["horizons"]["3 years"] for label in labels)
