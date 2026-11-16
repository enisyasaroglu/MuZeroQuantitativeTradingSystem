"""
Build the right environment for a dataset, so scripts do not need to know
which environment class goes with which data.
"""

from src.env.costs import CostModel
from src.env.multi_asset_env import MultiAssetTradingEnv
from src.env.trading_env import StockTradingEnv


def is_multi_asset(dataset: str) -> bool:
    return dataset == "multi_asset"


def make_env(dataset: str, df, window_size=None, cost_model: CostModel = None,
             risk_free_annual=None, **kwargs):
    """Environment for `dataset` ('base', 'extended' or 'multi_asset').

    Rewards are always the raw net log return (no Differential Sharpe),
    which is what every training and evaluation script uses. Extra keyword
    arguments go to the environment (for example `optimizer` for the
    multi-asset environment).
    """
    if is_multi_asset(dataset):
        return MultiAssetTradingEnv(df, use_dsr=False, window_size=window_size,
                                    cost_model=cost_model, risk_free_annual=risk_free_annual, **kwargs)
    return StockTradingEnv(df, use_dsr=False, window_size=window_size,
                           cost_model=cost_model, risk_free_annual=risk_free_annual, **kwargs)
