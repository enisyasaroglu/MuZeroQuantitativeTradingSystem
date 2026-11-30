"""
Tests for the multi-asset environment's accounting and for the paper
trading stack (broker, ledger, daily runner).
"""

import numpy as np
import pandas as pd
import pytest

import evaluate
from src.env.costs import CostModel
from src.env.multi_asset_env import MultiAssetTradingEnv
from src.env.trading_env import StockTradingEnv
from src.execution.broker import SimulatedBroker
from src.execution.ledger import Ledger
from src.execution.orders import Order, Side
from src.execution.paper_trader import PaperTrader

TICKERS = ["AAA", "BBB", "CCC"]


def panel(n=150, seed=0):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2020-01-01", periods=n).strftime("%Y-%m-%d")
    rows = []
    for k, tic in enumerate(TICKERS):
        returns = rng.normal(0.0003, 0.005 * (k + 1), n)
        rows += [{"date": d, "tic": tic, "log_return": r, "f": r * 10} for d, r in zip(dates, returns)]
    return pd.DataFrame(rows)


# Multi-asset environment
def test_observation_ends_with_current_weights():
    env = MultiAssetTradingEnv(panel(), use_dsr=False)
    env.reset()
    obs, *_ = env.step(1)  # equal weight
    assert obs.shape == env.observation_space.shape
    np.testing.assert_allclose(obs[-1, -3:], env.current_weights, rtol=1e-6)
    assert env.current_weights.sum() == pytest.approx(1.0)


def test_turnover_is_measured_from_drifted_weights():
    env = MultiAssetTradingEnv(panel(), use_dsr=False)
    env.reset()
    env.step(1)
    drifted = env.current_weights.copy()
    _, _, _, _, info = env.step(1)  # rebalance back to equal weight
    assert info["turnover"] == pytest.approx(np.abs(np.full(3, 1 / 3) - drifted).sum())
    assert 0 < info["turnover"] < 0.1


def test_portfolio_value_matches_hand_calculation():
    df = panel()
    env = MultiAssetTradingEnv(df, use_dsr=False, cost_model=CostModel(fee_rate=0.001))
    env.reset()
    t = env.current_step
    simple = np.expm1(env.raw_returns[t])
    env.step(2)  # all in the first asset
    expected = 100_000 * (1 + simple[0]) * np.exp(-0.001)
    assert env.portfolio_value == pytest.approx(expected)


def test_optimizer_weights_do_not_use_the_day_they_are_paid_on():
    df = panel()
    env_a = MultiAssetTradingEnv(df, use_dsr=False)
    env_a.reset()
    t = env_a.current_step
    weights_a = env_a._get_action_weights(env_a.n_actions - 1, t)

    changed = df.copy()
    day = sorted(df["date"].unique())[t]
    changed.loc[changed["date"] == day, "log_return"] += 0.5
    env_b = MultiAssetTradingEnv(changed, use_dsr=False)
    env_b.reset()
    np.testing.assert_allclose(env_b._get_action_weights(env_b.n_actions - 1, t), weights_a)


def test_window_end_is_truncated_and_last_return_is_used():
    df = panel(n=80)
    env = MultiAssetTradingEnv(df, use_dsr=False)
    env.reset()
    steps, truncated = 0, False
    while not truncated:
        _, _, terminated, truncated, info = env.step(1)
        assert terminated is False and "net_return" in info
        steps += 1
    assert steps == env.n_dates - env.lookback


# Broker
def test_broker_charges_commission_and_slippage():
    broker = SimulatedBroker(10_000, CostModel(fee_rate=0.001, slippage=0.0005))
    fill = broker.submit(Order("1", "2020-01-02", "X", Side.BUY, 10), close_price=100.0)
    assert fill.price == pytest.approx(100.05)
    assert fill.commission == pytest.approx(1.0)
    assert broker.cash == pytest.approx(10_000 - 1000.5 - 1.0)
    assert broker.equity({"X": 100.0}) == pytest.approx(10_000 - 0.5 - 1.0)
    with pytest.raises(ValueError):
        Order("2", "2020-01-02", "X", Side.SELL, 0)


# Paper trader
def single_asset_frame(n=200, seed=3):
    rng = np.random.default_rng(seed)
    log_returns = rng.normal(0.0004, 0.01, n)
    dates = pd.bdate_range("2021-01-01", periods=n).strftime("%Y-%m-%d")
    df = pd.DataFrame({"date": dates, "tic": "SPY", "log_return": log_returns, "f": rng.normal(size=n)})
    prices = pd.Series(100 * np.exp(np.cumsum(log_returns)), index=dates)
    return df, prices


def make_trader(df, prices, policy_key, db_path, run_id="r1"):
    env = StockTradingEnv(df, use_dsr=False)
    args = type("Args", (), {"sma_window": 20})()
    name, action_fn, _ = evaluate.build_single_baseline(policy_key, env, df, args)
    trader = PaperTrader(run_id=run_id, strategy_name=name, action_fn=action_fn, env=env,
                         prices=prices, symbol="SPY",
                         broker=SimulatedBroker(100_000, CostModel(fee_rate=0.001)),
                         ledger=Ledger(str(db_path)), settings={"policy": policy_key})
    return trader, env, action_fn


@pytest.mark.parametrize("policy", ["buy_and_hold", "sma", "cash"])
def test_paper_replay_matches_the_environment(tmp_path, policy):
    df, prices = single_asset_frame()
    trader, _, _ = make_trader(df, prices, policy, tmp_path / "p.db")
    trader.run_period()
    paper = np.array([e for _, e in trader.ledger.equity_curve("r1")])

    env = StockTradingEnv(df, use_dsr=False)
    args = type("Args", (), {"sma_window": 20})()
    _, action_fn, _ = evaluate.build_single_baseline(policy, env, df, args)
    result = evaluate.play_split(env, action_fn)
    # Paper equity on day i (marked at the close) equals the environment's
    # value after earning row i. Commission is charged in simple rather
    # than log terms, so allow a tiny relative difference.
    np.testing.assert_allclose(paper, result.portfolio_history, rtol=1e-4)


def test_running_a_day_twice_changes_nothing(tmp_path):
    df, prices = single_asset_frame()
    trader, _, _ = make_trader(df, prices, "sma", tmp_path / "p.db")
    first = trader.run_period()
    again = trader.run_period()
    assert all(r["status"] == "skipped" for r in again)
    n_orders = trader.ledger.conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    assert n_orders == sum(r["orders"] for r in first)


def test_a_stopped_run_resumes_from_the_ledger(tmp_path):
    df, prices = single_asset_frame()
    full, _, _ = make_trader(df, prices, "sma", tmp_path / "full.db")
    full.run_period()

    split_date = df["date"].iloc[120]
    part, _, _ = make_trader(df, prices, "sma", tmp_path / "part.db")
    part.run_period(end=split_date)
    part.ledger.close()
    resumed, _, _ = make_trader(df, prices, "sma", tmp_path / "part.db")
    resumed.run_period()

    resumed_curve, full_curve = resumed.ledger.equity_curve("r1"), full.ledger.equity_curve("r1")
    assert [d for d, _ in resumed_curve] == [d for d, _ in full_curve]
    assert [e for _, e in resumed_curve] == pytest.approx([e for _, e in full_curve])


def test_run_id_cannot_be_reused_with_other_settings(tmp_path):
    ledger = Ledger(str(tmp_path / "p.db"))
    ledger.ensure_run("r", "SMA", {"a": 1})
    ledger.ensure_run("r", "SMA", {"a": 1})
    with pytest.raises(ValueError):
        ledger.ensure_run("r", "SMA", {"a": 2})
