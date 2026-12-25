"""The built-in strategy library: declared settings, their validation, the
new strategies' rules, saved configurations and how portfolios pin them."""

import numpy as np
import pandas as pd
import pytest

from src.service.config import PortfolioConfig, Settings
from src.service.store import Store
from src.service.strategies import (BUILT_IN, InsufficientHistory, InverseVolatility, Momentum,
                                    MovingAverageCrossover, TrendFilter, describe, get_strategy)
from tests.test_service import TICKERS, FakeMarket, synthetic_prices


def trending(up=("SPY", "GLD"), days=320):
    """Prices where `up` rise steadily and the rest fall steadily."""
    index = pd.bdate_range("2024-01-01", periods=days)
    drift = np.array([0.001 if t in up else -0.001 for t in TICKERS])
    return pd.DataFrame(100 * np.exp(np.outer(np.arange(days), drift)), index=index, columns=TICKERS)


def prices_for(strategy, days=320):
    """Synthetic prices with the assets the strategy needs: exactly its fixed
    assets if it has them, else the test assets plus any it requires; at least
    a few days more than its lookback."""
    prices = synthetic_prices(max(days, strategy.lookback + 10)).adjusted
    required = getattr(strategy, "required_tickers", ())
    extra = [t for t in (*required, *getattr(strategy, "needs_tickers", ())) if t not in prices]
    rng = np.random.default_rng(1)
    for t in extra:
        prices[t] = 100 * np.exp(np.cumsum(rng.normal(0.0002, 0.01, len(prices))))
    return prices[list(required)] if required else prices


def weights_of(strategy, prices):
    """Call a strategy the way the daily engine does: with a context (dividends, cash rate,
    holdings) for the strategies that need one."""
    if not getattr(strategy, "uses_context", False):
        return strategy.target_weights(prices)
    from src.service.market_data import PriceHistory
    from src.service.strategies import StrategyContext

    paid = pd.DataFrame(0.0, index=prices.index, columns=prices.columns)
    paid.iloc[::21] = prices.iloc[::21] * 0.002  # about 2.4% a year
    history = PriceHistory(prices, prices, None, paid, pd.Series(0.01, index=prices.index))
    return strategy.target_weights(prices, StrategyContext(history, pd.Series(0.0, index=prices.columns)))


# quality_value reads the valuation ledger, not prices: tests/test_four_strategies.py
@pytest.mark.parametrize("name", sorted(set(BUILT_IN) - {"quality_value"}))
def test_every_built_in_gives_long_only_weights_with_defaults(name):
    strategy = get_strategy(name)
    prices = prices_for(strategy)
    weights = weights_of(strategy, prices)
    assert list(weights.index) == list(prices.columns)
    assert (weights >= 0).all() and weights.sum() <= 1 + 1e-9
    with pytest.raises(InsufficientHistory):
        weights_of(strategy, prices.iloc[:strategy.lookback - 1])
    info = describe(strategy)
    assert {p["name"] for p in info["param_spec"]} == set(strategy.params)


@pytest.mark.parametrize("params, message", [
    ({"nope": 3}, "no setting"),
    ({"k": 0}, "between"),
    ({"k": 2.5}, "whole number"),
    ({"k": True}, "number"),
    ({"window": float("nan")}, "number"),
])
def test_settings_are_checked(params, message):
    with pytest.raises(ValueError, match=message):
        get_strategy("momentum", params=params)


def test_rules_between_settings_and_strategies_without_settings():
    with pytest.raises(ValueError, match="shorter"):
        MovingAverageCrossover(fast=100, slow=100)
    with pytest.raises(ValueError, match="no setting"):
        get_strategy("equal_weight", params={"window": 10})
    with pytest.raises(ValueError, match="no setting"):
        get_strategy("muzero", params={"k": 1})  # its settings are seed and simulations


def test_the_old_momentum_name_still_means_top_three_over_six_months():
    prices = synthetic_prices(320).adjusted
    old = get_strategy("momentum_top3")
    assert old.params == {"k": 3, "window": 126}
    pd.testing.assert_series_equal(old.target_weights(prices), Momentum(k=3, window=126).target_weights(prices))
    assert get_strategy("momentum_top3", params={"k": 2}).k == 2


def test_momentum_with_more_slots_than_assets_stays_fully_invested():
    weights = Momentum(k=10).target_weights(trending(up=TICKERS))
    assert weights.sum() == pytest.approx(1.0)


def test_trend_rules_hold_rising_assets_and_skip_falling_ones():
    prices = trending(up=("SPY", "GLD"))
    for strategy in (TrendFilter(), MovingAverageCrossover(fast=20, slow=100)):
        weights = strategy.target_weights(prices)
        assert set(weights[weights > 0].index) == {"SPY", "GLD"}
        assert weights["SPY"] == pytest.approx(1 / len(TICKERS))  # the rest stays in cash


def test_inverse_volatility_gives_calmer_assets_more():
    rng = np.random.default_rng(1)
    scale = np.array([0.02, 0.01, 0.03, 0.004, 0.008, 0.012])
    returns = rng.normal(0, 1, size=(200, len(TICKERS))) * scale
    prices = pd.DataFrame(100 * np.exp(np.cumsum(returns, axis=0)), columns=TICKERS,
                          index=pd.bdate_range("2024-01-01", periods=200))
    weights = InverseVolatility(window=120).target_weights(prices)
    assert weights.sum() == pytest.approx(1.0)
    assert weights.idxmax() == "IEF" and weights.idxmin() == "EEM"


def test_portfolios_store_every_setting_and_old_records_have_none(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    store.create_portfolio("fast_trend", PortfolioConfig(strategy="ma_crossover", tickers=TICKERS,
                                                         strategy_params={"fast": 20}))
    assert store.portfolio_config("fast_trend").strategy_params == {"fast": 20, "slow": 200}
    with pytest.raises(ValueError, match="between"):
        store.create_portfolio("bad", PortfolioConfig(strategy="trend_filter", tickers=TICKERS,
                                                      strategy_params={"window": 5}))
    record = PortfolioConfig(strategy="momentum_top3", tickers=TICKERS).to_dict()
    del record["strategy_params"]
    assert PortfolioConfig.from_dict(record).strategy_params == {}


@pytest.fixture
def client(tmp_path):
    from fastapi.testclient import TestClient

    from src.service.api import create_app

    settings = Settings(database_url=f"sqlite:///{tmp_path / 'trading.db'}", tickers=TICKERS,
                        strategies=("equal_weight",), api_token="secret")
    store = Store(settings.database_url)
    return TestClient(create_app(store, settings, FakeMarket(synthetic_prices()), research_root=str(tmp_path),
                                 ui_dir=str(tmp_path)))


AUTH = {"Authorization": "Bearer secret"}


def test_saved_configurations_can_be_created_changed_and_deleted(client):
    body = {"strategy": "momentum", "params": {"k": 2}, "description": "two best"}
    assert client.put("/api/presets/top_two", json=body).status_code == 401
    saved = client.put("/api/presets/top_two", json=body, headers=AUTH).json()
    assert saved["params"] == {"k": 2, "window": 126} and saved["strategy"] == "momentum"

    body["params"] = {"k": 2, "window": 63}
    client.put("/api/presets/top_two", json=body, headers=AUTH)
    assert [p["params"]["window"] for p in client.get("/api/presets").json()] == [63]

    for bad in ({"strategy": "momentum", "params": {"k": 99}}, {"strategy": "muzero"}, {"strategy": "user:x@1"}):
        assert client.put("/api/presets/broken", json=bad, headers=AUTH).status_code == 422
    assert client.put("/api/presets/Bad Name", json=body, headers=AUTH).status_code == 422

    assert client.delete("/api/presets/top_two", headers=AUTH).status_code == 204
    assert client.delete("/api/presets/top_two", headers=AUTH).status_code == 404
    assert client.get("/api/presets").json() == []


def test_api_creates_portfolios_with_settings_and_lists_their_spec(client):
    body = {"portfolio_id": "slow_trend", "strategy": "trend_filter", "tickers": list(TICKERS),
            "strategy_params": {"window": 150}}
    created = client.post("/api/portfolios", json=body, headers=AUTH)
    assert created.status_code == 201
    assert created.json()["config"]["strategy_params"] == {"window": 150}
    body.update(portfolio_id="bad_trend", strategy_params={"window": 1})
    assert client.post("/api/portfolios", json=body, headers=AUTH).status_code == 422

    listed = {s["name"]: s for s in client.get("/api/strategies").json()}
    assert set(BUILT_IN) <= set(listed)
    assert listed["trend_filter"]["portfolios"] == ["slow_trend"]
    fast = listed["ma_crossover"]["param_spec"][0]
    assert {k: fast[k] for k in ("name", "label", "default", "min", "max", "integer")} == {
        "name": "fast", "label": "Fast average (days)", "default": 50, "min": 5, "max": 100, "integer": True}
    assert fast["help"] and fast["source"]


@pytest.mark.parametrize("name, params", [
    ("equal_weight", {}), ("risk_parity", {}), ("risk_parity", {"window": 30}),
    ("momentum", {}), ("momentum", {"k": 2, "window": 63}), ("momentum", {"k": 9}),
    ("trend_filter", {}), ("trend_filter", {"window": 50}),
    ("inverse_volatility", {}), ("ma_crossover", {}), ("ma_crossover", {"fast": 10, "slow": 40}),
    ("hrp", {}), ("hrp", {"window": 30}), ("min_variance", {}), ("min_variance", {"max_weight": 0.1}),
    ("min_variance", {"shrink": 1}),
    ("reversal", {}), ("reversal", {"k": 3, "window": 10}),
    ("stock_ranker", {}), ("stock_ranker", {"k": 2, "window": 126, "vol_days": 21, "trend_days": 50}),
    ("stock_ranker", {"k": 3, "momentum_weight": 0.5, "lowvol_weight": 1.0, "trend": 0}),
    ("vol_trend", {}), ("vol_trend", {"window": 63, "vol_days": 20, "target_vol": 0.4, "max_weight": 0.3}),
    ("vol_managed", {}), ("vol_managed", {"vol_days": 63, "target_vol": 0.03}),
    ("black_litterman", {}), ("black_litterman", {"window": 63, "ic": 0.2, "max_weight": 0.25}),
    ("blend", {}), ("blend", {"risk_parity": 0, "vol_trend": 0, "min_variance": 1}),
    ("blend", {"momentum": 0, "min_variance": 1}),
    ("blend", {"risk_parity": 0, "momentum": 0, "vol_trend": 0, "steady_core": 1, "multi_trend": 1}),
    ("market_hedge", {}), ("market_hedge", {"window": 20, "band": 0.01, "hedge": 0.5}),
    ("dual_momentum", {}), ("dual_momentum", {"window": 63, "multi_horizon": 1}),
    ("trend_hedge", {}), ("trend_hedge", {"window": 20, "hedge": 0.5}),
    ("exp_gradient", {}), ("exp_gradient", {"window": 30, "eta": 0.5}),
    ("multi_trend", {}), ("multi_trend", {"vol_days": 20, "target_vol": 0.3, "max_weight": 0.5}),
])
def test_the_editor_copy_of_a_built_in_gives_the_same_weights(name, params):
    """The code shown as a strategy's logic, and copied into the editor, is the
    strategy: run in the sandbox, it gives the built-in's weights."""
    from src.service.code_strategy import CodeStrategy, inspect_code

    built_in = get_strategy(name, params=params)
    code = built_in.editor_code()
    prices = prices_for(built_in)
    lookback = inspect_code(code, list(prices.columns))["lookback"]
    assert lookback == built_in.lookback
    days = prices.index[-8:]
    copied = CodeStrategy("copy", 1, code, lookback).targets_for(prices, days)
    for day in days:
        expected = built_in.target_weights(prices.loc[:day])
        pd.testing.assert_series_equal(copied[day.date().isoformat()], expected, check_names=False, atol=1e-9)


def test_api_renders_a_built_in_as_code(client):
    body = client.get("/api/strategies/ma_crossover/code", params={"params": '{"fast": 20}'}).json()
    assert body["params"] == {"fast": 20, "slow": 200} and "sma(prices, 20) > sma(prices, 200)" in body["code"]
    assert client.get("/api/strategies/momentum_top3/code").json()["params"] == {"k": 3, "window": 126}
    assert client.get("/api/strategies/muzero/code").status_code == 404
    assert client.get("/api/strategies/momentum/code", params={"params": '{"k": 0}'}).status_code == 422
    listed = {s["name"]: s for s in client.get("/api/strategies").json()}
    assert "def target_weights" in listed["trend_filter"]["code"] and listed["muzero"]["code"] is None


@pytest.mark.parametrize("name", sorted(BUILT_IN))
def test_every_built_in_explains_itself_and_its_settings(name):
    info = describe(get_strategy(name))
    about = info["about"]
    assert about["principle"] and about["strengths"] and about["weaknesses"] and about["references"]
    assert about["suits"] and about["in_practice"]
    assert all(p["help"] and p["source"] for p in info["param_spec"])


def test_minimum_variance_prefers_calm_assets_within_its_cap():
    rng = np.random.default_rng(0)
    index = pd.bdate_range("2024-01-01", periods=200)
    vols = np.array([0.02, 0.02, 0.02, 0.02, 0.005, 0.005])[:len(TICKERS)]
    prices = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0, vols, (200, len(TICKERS))), axis=0)),
                          index=index, columns=TICKERS)
    weights = get_strategy("min_variance", params={"max_weight": 0.4}).target_weights(prices)
    assert weights.sum() == pytest.approx(1.0) and weights.max() <= 0.4 + 1e-6
    calm = [t for t, v in zip(TICKERS, vols) if v < 0.01]
    assert weights[calm].sum() > 0.6
    assert get_strategy("min_variance", params={"max_weight": 0.1}).target_weights(prices).max() <= (
        1 / len(TICKERS) + 1e-6)  # an impossible cap is raised to 1/N: equal weight


def test_ledoit_wolf_matches_scikit_learn_and_is_off_unless_asked_for():
    from sklearn.covariance import ledoit_wolf as reference

    from src.service.strategy_library import ledoit_wolf

    rng = np.random.default_rng(1)
    sample = rng.normal(0, 0.01, (60, 14)) @ rng.normal(0, 1, (14, 14))
    np.testing.assert_allclose(ledoit_wolf(sample), reference(sample)[0], rtol=1e-10)
    assert get_strategy("min_variance").params["shrink"] == 0


def test_reversal_holds_the_recent_losers():
    prices = trending(up=("SPY", "GLD"), days=30)
    weights = get_strategy("reversal", params={"k": 2, "window": 5}).target_weights(prices)
    assert weights[["SPY", "GLD"]].sum() == 0 and weights.sum() == pytest.approx(1.0)


def test_stock_ranker_holds_calm_winners_in_an_uptrend_and_leaves_losers_out():
    """Steady drifts set the momentum ranks and a fixed zigzag the volatility ranks.
    EFA has the best momentum but is volatile; SPY and EEM rise and are calm."""
    days = 300
    index = pd.bdate_range("2024-01-01", periods=days)
    drift = {"SPY": 0.001, "EFA": 0.0015, "EEM": 0.0009, "IEF": -0.001, "TLT": -0.001, "GLD": 0.0005}
    zigzag = {"SPY": 0.002, "EFA": 0.02, "EEM": 0.003, "IEF": 0.004, "TLT": 0.005, "GLD": 0.03}
    sign = np.where(np.arange(days) % 2 == 0, 1.0, -1.0)
    steps = np.column_stack([drift[t] + zigzag[t] * sign for t in TICKERS])
    prices = pd.DataFrame(100 * np.exp(np.cumsum(steps, axis=0)), index=index, columns=TICKERS)
    ranker = get_strategy("stock_ranker", params={"k": 2, "lowvol_weight": 1.0})
    scores = ranker.scores(prices)
    assert "IEF" not in scores and "TLT" not in scores  # falling: below their trend average
    assert list(scores.index[:3]) == ["SPY", "EEM", "EFA"]
    weights = ranker.target_weights(prices)
    assert weights[["SPY", "EEM"]].tolist() == [0.5, 0.5] and weights.sum() == pytest.approx(1.0)
    falling = pd.DataFrame(np.outer(np.exp(-0.001 * np.arange(days)), np.full(len(TICKERS), 100.0)),
                           index=index, columns=TICKERS)  # every asset falls
    assert falling.notna().all().all() and ranker.target_weights(falling).sum() == 0  # all cash


def test_stock_ranker_switches_change_what_it_holds():
    days = 300
    index = pd.bdate_range("2024-01-01", periods=days)
    drift = {"SPY": 0.001, "EFA": 0.0015, "EEM": 0.0009, "IEF": -0.001, "TLT": -0.001, "GLD": 0.0005}
    zigzag = {"SPY": 0.002, "EFA": 0.02, "EEM": 0.003, "IEF": 0.004, "TLT": 0.005, "GLD": 0.03}
    sign = np.where(np.arange(days) % 2 == 0, 1.0, -1.0)
    prices = pd.DataFrame(100 * np.exp(np.cumsum(np.column_stack([drift[t] + zigzag[t] * sign for t in TICKERS]),
                                                 axis=0)), index=index, columns=TICKERS)
    assert list(get_strategy("stock_ranker", params={"k": 1}).scores(prices).index[:1]) == ["EFA"]  # momentum only
    calm_only = get_strategy("stock_ranker", params={"k": 1, "momentum_weight": 0, "lowvol_weight": 1, "trend": 0})
    assert calm_only.scores(prices).index[0] == "SPY" and "TLT" in calm_only.scores(prices)  # trend rule off
    with pytest.raises(ValueError, match="both be 0"):
        get_strategy("stock_ranker", params={"momentum_weight": 0, "lowvol_weight": 0})
    trend = describe(get_strategy("stock_ranker"))
    assert next(p for p in trend["param_spec"] if p["name"] == "trend")["switch"] is True
    assert trend["recommended_rebalance"] == "monthly"
    assert describe(get_strategy("equal_weight"))["recommended_rebalance"] == "daily"


def test_vol_trend_sizes_by_risk_without_leverage():
    days = 300
    index = pd.bdate_range("2024-01-01", periods=days)
    sign = np.where(np.arange(days) % 2 == 0, 1.0, -1.0)
    drift = {"SPY": 0.001, "EFA": 0.001, "EEM": 0.001, "IEF": 0.001, "TLT": -0.001, "GLD": -0.001}
    zigzag = {"SPY": 0.02, "EFA": 0.01, "EEM": 0.005, "IEF": 0.005, "TLT": 0.005, "GLD": 0.005}
    prices = pd.DataFrame(100 * np.exp(np.cumsum(np.column_stack([drift[t] + zigzag[t] * sign for t in TICKERS]),
                                                 axis=0)), index=index, columns=TICKERS)
    weights = get_strategy("vol_trend", params={"target_vol": 0.10}).target_weights(prices)
    assert weights[["TLT", "GLD"]].sum() == 0  # downtrends stay in cash
    assert weights["SPY"] < weights["EFA"] < weights["EEM"]  # calmer gets more
    assert weights["SPY"] == pytest.approx(weights["EFA"] / 2, rel=0.05)  # in inverse proportion to volatility
    assert weights.sum() < 1
    big = get_strategy("vol_trend", params={"target_vol": 0.4, "max_weight": 1.0}).target_weights(prices)
    assert big.sum() == pytest.approx(1.0)  # scaled down to 100%, never leveraged
    capped = get_strategy("vol_trend", params={"target_vol": 0.4, "max_weight": 0.3}).target_weights(prices)
    assert capped.max() <= 0.3 + 1e-12


def test_vol_managed_holds_cash_in_proportion_to_volatility_above_target():
    calm = trending(up=TICKERS)  # steady prices: almost no volatility, fully invested
    assert get_strategy("vol_managed").target_weights(calm).sum() == pytest.approx(1.0)
    prices = synthetic_prices(320).adjusted
    vol = prices.pct_change().iloc[-21:].mean(axis=1).std() * np.sqrt(252)
    weights = get_strategy("vol_managed", params={"target_vol": vol / 2}).target_weights(prices)
    assert weights.sum() == pytest.approx(0.5) and weights.nunique() == 1  # half invested, equal split


def test_black_litterman_stays_near_equal_weight_with_weak_views_and_tilts_to_winners_with_strong_ones():
    prices = synthetic_prices(320).adjusted
    weak = get_strategy("black_litterman", params={"ic": 0.01}).target_weights(prices)
    strong = get_strategy("black_litterman", params={"ic": 0.2, "max_weight": 1.0}).target_weights(prices)
    assert weak.sum() == pytest.approx(1.0) and (weak - 1 / len(TICKERS)).abs().max() < 0.1
    momentum = prices.iloc[-1] / prices.iloc[-127] - 1
    assert strong[momentum.idxmax()] > weak[momentum.idxmax()]
    assert strong[momentum.idxmin()] <= weak[momentum.idxmin()]
    capped = get_strategy("black_litterman", params={"ic": 0.2, "max_weight": 0.25}).target_weights(prices)
    assert capped.max() <= 0.25 + 1e-6


def test_the_blend_is_the_average_of_its_parts():
    prices = synthetic_prices(320).adjusted
    parts = [get_strategy(name).target_weights(prices) for name in ("risk_parity", "momentum", "vol_trend")]
    pd.testing.assert_series_equal(get_strategy("blend").target_weights(prices), sum(parts) / 3)
    only = get_strategy("blend", params={"risk_parity": 0, "momentum": 0, "vol_trend": 0, "min_variance": 1})
    pd.testing.assert_series_equal(only.target_weights(prices), get_strategy("min_variance").target_weights(prices))
    assert only.lookback == get_strategy("min_variance").lookback
    with pytest.raises(ValueError, match="at least one"):
        get_strategy("blend", params={"risk_parity": 0, "momentum": 0, "vol_trend": 0})


def test_a_blend_of_steady_core_and_trend_is_their_average_and_needs_spy_and_gold():
    prices = synthetic_prices(320).adjusted
    mix = get_strategy("blend", params={"risk_parity": 0, "momentum": 0, "vol_trend": 0,
                                        "steady_core": 1, "multi_trend": 1})
    parts = [get_strategy(name).target_weights(prices) for name in ("steady_core", "multi_trend")]
    pd.testing.assert_series_equal(mix.target_weights(prices), sum(parts) / 2)
    assert mix.needs_tickers == ("GLD", "SPY") and get_strategy("blend").needs_tickers == ()


def series(values, days=60):
    """A price path that moves linearly from values[0] to values[1]."""
    return np.linspace(values[0], values[1], days)


def test_market_hedge_is_long_above_the_average_short_below_and_in_cash_inside_the_band():
    index = pd.bdate_range("2024-01-01", periods=60)
    rising = pd.DataFrame({"SPY": series((100, 130)), "SH": series((100, 77))}, index=index)
    falling = pd.DataFrame({"SPY": series((130, 100)), "SH": series((77, 100))}, index=index)
    hedge = get_strategy("market_hedge", params={"window": 50})
    assert hedge.target_weights(rising).to_dict() == {"SPY": 1.0, "SH": 0.0}
    assert hedge.target_weights(falling).to_dict() == {"SPY": 0.0, "SH": 1.0}
    flat = falling.copy()
    flat.iloc[-1, 0] = flat["SPY"].iloc[-50:].mean() * 0.99  # 1% under the average
    assert get_strategy("market_hedge_adv", params={"window": 50}).target_weights(flat).sum() == 0
    assert get_strategy("market_hedge", params={"window": 50, "hedge": 0.5}).target_weights(falling)["SH"] == 0.5


def test_dual_momentum_holds_the_stronger_stock_fund_or_bonds():
    index = pd.bdate_range("2024-01-01", periods=300)
    prices = pd.DataFrame({"SPY": series((100, 120), 300), "EFA": series((100, 130), 300),
                           "AGG": series((100, 102), 300), "BIL": series((100, 104), 300)}, index=index)
    weights = get_strategy("dual_momentum").target_weights(prices)
    assert weights["EFA"] == 1.0 and weights.sum() == 1.0
    prices["SPY"] = series((100, 103), 300)  # US stocks below T-bills: bonds
    assert get_strategy("dual_momentum").target_weights(prices)["AGG"] == 1.0


def test_trend_hedge_puts_idle_cash_into_sh_only_while_spy_falls():
    index = pd.bdate_range("2024-01-01", periods=60)
    prices = pd.DataFrame({"SPY": series((130, 100)), "GLD": series((100, 130)), "TLT": series((130, 100)),
                           "SH": series((77, 100))}, index=index)
    weights = get_strategy("trend_hedge", params={"window": 50}).target_weights(prices)
    assert weights.to_dict() == pytest.approx({"SPY": 0, "GLD": 1 / 3, "TLT": 0, "SH": 2 / 3})
    prices["SPY"] = series((100, 130))  # the market rises: TLT's share stays in cash
    weights = get_strategy("trend_hedge", params={"window": 50}).target_weights(prices)
    assert weights.to_dict() == pytest.approx({"SPY": 1 / 3, "GLD": 1 / 3, "TLT": 0, "SH": 0})


def test_strategy_codes_name_default_settings_and_variants():
    from src.service.strategies import canonical_name, code_of

    assert code_of("equal_weight") == "equal_weight_base" and code_of("market_hedge_adv") == "market_hedge_adv"
    assert canonical_name("risk_parity_base") == "risk_parity"
    assert canonical_name("dual_momentum_adv") == "dual_momentum"
    assert get_strategy("trend_filter_base").params == {"window": 200}
    info = describe(get_strategy("market_hedge"))
    assert info["strategy_code"] == "market_hedge_base"
    assert info["variants"] == [
        {"name": "market_hedge_adv", "title": "Market Hedge (Advanced)", "params": {"band": 0.02}}]


def test_a_portfolio_must_hold_the_assets_its_strategy_needs():
    with pytest.raises(ValueError, match="needs"):
        PortfolioConfig(strategy="trend_hedge", initial_cash=1000, fee_rate=0, slippage=0,
                        tickers=("SPY", "GLD")).validate()
    with pytest.raises(ValueError, match="trades exactly"):
        PortfolioConfig(strategy="dual_momentum", initial_cash=1000, fee_rate=0, slippage=0,
                        tickers=("SPY", "EFA")).validate()
    PortfolioConfig(strategy="trend_hedge", initial_cash=1000, fee_rate=0, slippage=0,
                    tickers=("SPY", "GLD", "SH")).validate()


def test_every_strategy_has_a_category():
    from src.service.strategies import CATEGORIES, all_strategies

    assert set(all_strategies()) <= set(CATEGORIES)
    assert describe(get_strategy("ml_ranker"))["category"] == "Machine learning"


def test_ml_ranker_trains_only_on_the_past_and_holds_predicted_risers():
    """Assets with steady drifts: the model learns that the rising ones keep rising.
    A change to prices after the training cutoff must not change the model."""
    ranker = get_strategy("ml_ranker", params={"k": 2, "train_years": 1})
    prices = trending(up=("SPY", "GLD"), days=ranker.lookback + 30)
    rng = np.random.default_rng(0)
    prices = prices * np.exp(rng.normal(0, 0.002, prices.shape))
    weights = ranker.target_weights(prices)
    assert set(weights[weights > 0].index) == {"SPY", "GLD"} and weights.sum() == pytest.approx(1.0)
    model = ranker.model(prices)
    shocked = prices.copy()
    shocked.iloc[-1] *= 2  # today's prices are after the cutoff (end of last month)
    assert ranker.model(shocked) is model


def test_exponentiated_gradient_moves_toward_winners_and_stays_equal_with_no_learning():
    prices = trending(up=("SPY",), days=80)
    learned = get_strategy("exp_gradient", params={"window": 60, "eta": 1.0}).target_weights(prices)
    assert learned["SPY"] == learned.max() and learned.sum() == pytest.approx(1.0)
    flat = get_strategy("exp_gradient", params={"window": 60, "eta": 0.0}).target_weights(prices)
    assert flat.tolist() == pytest.approx([1 / 6] * 6)


def test_strategy_bandit_shares_follow_results_and_zero_learning_is_an_equal_blend():
    bandit = get_strategy("strategy_bandit")
    prices = prices_for(bandit)
    shares = bandit.shares(prices)
    assert shares.sum() == pytest.approx(1.0) and set(shares.index) == set(bandit.EXPERTS)
    blend = get_strategy("strategy_bandit", params={"eta": 0.0})
    assert blend.shares(prices).tolist() == pytest.approx([1 / 6] * 6)
    expected = sum(bandit.expert_weights(n, prices, prices.index[-1]) for n in bandit.EXPERTS) / 6
    pd.testing.assert_series_equal(blend.target_weights(prices), expected)


def test_regime_switch_records_past_months_by_condition_and_holds_the_best_predicted():
    switch = get_strategy("regime_switch", params={"train_years": 3})
    prices = prices_for(switch)
    past, now = switch.table(prices)
    assert set(past["condition"]) <= set(switch.CONDITIONS) and now in switch.CONDITIONS
    assert 34 <= len(past) <= 37 and set(switch.EXPERTS) <= set(past.columns)
    decision = switch.decide(prices)
    same = past[past["condition"] == now]
    assert decision["months"] == len(same)
    if decision["pick"] is None:
        assert len(same) < switch.min_months
    else:
        assert decision["pick"] == same[list(switch.EXPERTS)].mean().idxmax()
        pd.testing.assert_series_equal(switch.target_weights(prices),
                                       switch.expert_weights(decision["pick"], prices, prices.index[-1]))


def test_regime_switch_picks_the_best_average_in_todays_condition_or_blends_when_rare():
    switch = get_strategy("regime_switch", params={"train_years": 3})
    prices = prices_for(switch)
    experts = list(switch.EXPERTS)
    rows = ([{"condition": "up-calm", **{n: 0.0 for n in experts}, "momentum": 0.02} for _ in range(6)]
            + [{"condition": "down-wild", **{n: 0.0 for n in experts}, "trend_filter": 0.03} for _ in range(5)])
    past = pd.DataFrame(rows)
    switch.table = lambda p: (past, "up-calm")
    assert switch.decide(prices)["pick"] == "momentum"
    pd.testing.assert_series_equal(switch.target_weights(prices),
                                   switch.expert_weights("momentum", prices, prices.index[-1]))
    switch.table = lambda p: (past, "down-wild")   # only 5 months: fewer than 6
    assert switch.decide(prices)["pick"] is None
    blend = sum(switch.expert_weights(n, prices, prices.index[-1]) for n in experts) / 6
    pd.testing.assert_series_equal(switch.target_weights(prices), blend)


def test_steady_core_keeps_gold_fixed_and_cuts_spy_in_proportion_to_its_volatility():
    prices = prices_for(get_strategy("steady_core"))
    vol = prices["SPY"].pct_change().iloc[-21:].std() * np.sqrt(252)
    wild = get_strategy("steady_core", params={"target_vol": vol / 2}).target_weights(prices)
    assert wild["GLD"] == pytest.approx(0.20) and wild["SPY"] == pytest.approx(0.80 * 0.5)
    assert wild.sum() == pytest.approx(0.60)   # the rest is cash, and nothing else is held
    calm = get_strategy("steady_core", params={"target_vol": min(0.4, vol * 2)}).target_weights(prices)
    assert calm["SPY"] == pytest.approx(0.80)
    plain = get_strategy("steady_core", params={"target_vol": vol / 2, "manage": 0}).target_weights(prices)
    assert plain["GLD"] == pytest.approx(0.20) and plain["SPY"] == pytest.approx(0.80)


def test_a_new_portfolio_without_a_losing_day_is_summarised_as_valid_json():
    import json

    from src.service.api import summarise
    curve = [{"date": f"2026-12-{d}", "equity": e, "cash": e, "drawdown": 0.0, "source": "live"}
             for d, e in ((14, 100_000.0), (15, 100_017.0), (16, 100_034.0))]
    portfolio = {"portfolio_id": "new", "strategy": "vol_managed", "config": '{"tickers": ["SPY"]}', "active": True,
                 "kill_switch": False, "kill_reason": None, "initial_cash": 100_000.0}
    out = summarise(portfolio, curve)   # no T-bill rate, as when FRED refuses
    assert out["sortino"] is None and out["total_return"] > 0
    json.dumps(out, allow_nan=False)
