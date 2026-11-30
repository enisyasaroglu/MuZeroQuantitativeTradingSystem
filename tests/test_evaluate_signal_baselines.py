"""
The evaluator plays rule-based strategies with a one-day lag, using price
history from before the split to warm up long lookbacks.
"""

import numpy as np
import pandas as pd
import pytest

import evaluate
from src.env.trading_env import StockTradingEnv
from src.strategies import MomentumStrategy


def history_and_split(n_hist=400, n_split=150, seed=0):
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2018-01-01", periods=n_hist, freq="B")
    history = pd.Series(rng.normal(0.0005, 0.01, n_hist), index=dates)
    split_dates = dates[-n_split:]
    df = pd.DataFrame({
        "date": split_dates.strftime("%Y-%m-%d"),
        "tic": "SYN",
        "log_return": history.loc[split_dates].to_numpy(),
        "f1": rng.normal(size=n_split),
    })
    return history, df


def test_signal_strategy_uses_history_and_lags_by_one_day(monkeypatch):
    history, df = history_and_split()
    monkeypatch.setattr(evaluate, "load_return_history", lambda frame: history)
    env = StockTradingEnv(df, use_dsr=False)
    name, action_fn, meta = evaluate.build_signal_strategy("momentum", env, df)
    result = evaluate.play_split(env, action_fn)

    expected = pd.Series(MomentumStrategy().actions(history), index=history.index)
    traded_dates = pd.to_datetime(df["date"].iloc[result.step_indices])
    assert result.positions == expected.loc[traded_dates].tolist()
    assert meta["history"] == "full downloaded history"
    assert name == "Momentum(126,5)"

    # The action on a day never depends on that day's return: changing it
    # leaves the action unchanged.
    t = 100
    changed = history.copy()
    changed.iloc[-len(df) + t] += 0.5
    redo = pd.Series(MomentumStrategy().actions(changed), index=history.index)
    assert redo.iloc[-len(df) + t] == expected.iloc[-len(df) + t]


def test_signal_strategy_falls_back_to_split_without_history(monkeypatch):
    _, df = history_and_split()
    monkeypatch.setattr(evaluate, "load_return_history", lambda frame: None)
    env = StockTradingEnv(df, use_dsr=False)
    _, action_fn, meta = evaluate.build_signal_strategy("trend", env, df)
    evaluate.play_split(env, action_fn)
    assert meta["history"] == "split only"


@pytest.mark.parametrize("key", sorted(evaluate.SIGNAL_STRATEGIES))
def test_every_signal_strategy_is_a_baseline(key):
    assert key in evaluate.BASELINES


def test_evaluation_log_only_appends(tmp_path):
    """Earlier rows stay byte for byte, even when new columns appear."""
    path = tmp_path / "log.csv"
    old = "timestamp,agent,total_return\n2026-10-01,PPO,-0.16827812240268414\n"
    path.write_text(old)
    evaluate.append_log(str(path), {"timestamp": "2026-11-01", "agent": "Cash",
                                    "total_return": 0.0, "dataset": "base"})
    lines = path.read_text().splitlines()
    assert lines[0] == "timestamp,agent,total_return,dataset"
    assert lines[1] == "2026-10-01,PPO,-0.16827812240268414,"
    assert lines[2] == "2026-11-01,Cash,0.0,base"
    evaluate.append_log(str(path), {"timestamp": "2026-11-02", "agent": "PPO",
                                    "total_return": 0.1, "dataset": "base"})
    assert path.read_text().splitlines()[:3] == lines
