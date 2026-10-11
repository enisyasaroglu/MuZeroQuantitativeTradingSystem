"""
Exact accounting for short positions.

A short position held for one day earns the negative of the asset's
simple return: 1 - (exp(r) - 1) = 2 - exp(r) per unit of capital, where r
is the day's log return. Crediting exp(-r) instead overstates the result
by about r squared, always in favour of the short.

The check below plays one day with a known log return and compares the
environment's portfolio value with the exact figures for a long and a
short position. No fee applies because the starting position is entered
at zero cost in this test, so only the entry fee is expected.
"""

import numpy as np
import pandas as pd
import pytest

from configs.base_config import config
from src.env.trading_env import StockTradingEnv

DAY_RETURN = 0.04


def make_df(n=100):
    """Build a frame of zero returns with one large move on the first traded day."""
    returns = np.zeros(n)
    returns[config.LOOKBACK_WINDOW] = DAY_RETURN
    return pd.DataFrame(
        {
            "date": pd.bdate_range("2020-01-01", periods=n),
            "tic": "TEST",
            "log_return": returns,
            "log_return_norm": returns,
        }
    )


def one_day_value(action):
    """Return the portfolio value after one step with the given action."""
    env = StockTradingEnv(make_df(), use_dsr=False)
    env.reset()
    env.step(action)
    return env.portfolio_value


def test_long_matches_exact_simple_return():
    fee = config.TRANSACTION_FEE
    expected = config.INITIAL_CAPITAL * np.exp(DAY_RETURN - fee)
    assert one_day_value(2) == pytest.approx(expected, rel=1e-9)


def test_short_matches_exact_simple_return():
    """An exact short earns 2 - exp(r) - 1 per day, net of the entry fee."""
    fee = config.TRANSACTION_FEE
    exact_gross = 1.0 - (np.exp(DAY_RETURN) - 1.0)
    expected = config.INITIAL_CAPITAL * exact_gross * np.exp(-fee)
    assert one_day_value(0) == pytest.approx(expected, rel=1e-6)
    