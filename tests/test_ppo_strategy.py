"""PPO as a service strategy: it loads the trained policy, reuses MuZero's
observation, and decides deterministically from past data only.
Uses the model committed in models/ppo_multi_asset."""

import pandas as pd
import pytest

from src.service.market_data import PriceHistory
from src.service.ppo_strategy import has_model
from src.service.strategies import StrategyContext, describe, get_strategy
from tests.test_service import TICKERS, synthetic_prices

pytestmark = pytest.mark.skipif(not has_model(), reason="PPO model files not present")


def holdings(**weights):
    return pd.Series({t: weights.get(t, 0.0) for t in TICKERS})


def test_ppo_decides_deterministically_from_past_bars_only():
    ppo = get_strategy("ppo")
    history = synthetic_prices(300)
    day = history.close.index[-20].date()
    first = ppo.decide(history.up_to(day), holdings())
    assert 0 <= first < 9 and ppo.decide(history.up_to(day), holdings()) == first
    future = {k: v.copy() for k, v in history.bars.items()}
    future["high"].iloc[-10:] *= 1.5
    assert ppo.decide(PriceHistory(history.adjusted, history.close, future).up_to(day), holdings()) == first


def test_ppo_gives_long_only_weights_and_describes_itself():
    ppo = get_strategy("ppo", params={"seed": 2})
    history = synthetic_prices(300)
    weights = ppo.target_weights(history.adjusted, StrategyContext(history, holdings()))
    assert list(weights.index) == list(history.adjusted.columns)
    assert (weights >= -1e-12).all() and weights.sum() <= 1 + 1e-9
    info = describe(ppo)
    assert info["kind"] == "learned" and info["category"] == "Machine learning" and info["code"] is None
    assert info["model"]["trained_until"] == "2021-03-12"
