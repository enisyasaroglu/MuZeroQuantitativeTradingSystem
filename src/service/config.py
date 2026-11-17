"""
Service settings, read from environment variables.

Everything that differs between a laptop, Docker and a cloud deployment
(database, API token, money, limits) comes from the environment, so the
same code and image run everywhere. Defaults are safe for local use.

    TRADING_DATABASE_URL   sqlite:///data/service/trading.db
                           (postgresql+psycopg://user:pass@host/db in Docker or AWS)
    TRADING_TICKERS        SPY,EFA,EEM,IEF,TLT,GLD
    TRADING_STRATEGIES     equal_weight,risk_parity,momentum_top3
    TRADING_INITIAL_CASH   100000
    TRADING_FEE_RATE       0.001     (0.1% of traded value)
    TRADING_SLIPPAGE       0.0002    (2 bp worse than the close)
    TRADING_MAX_WEIGHT, TRADING_MAX_GROSS, TRADING_MAX_DRAWDOWN,
    TRADING_MAX_DAILY_LOSS, TRADING_MIN_TRADE_VALUE    risk limits
    TRADING_API_TOKEN      required for API calls that change state;
                           if unset, those calls are refused
"""

import os
from dataclasses import dataclass
from typing import Optional, Tuple

from src.pipeline.asset_registry import get_tickers


@dataclass(frozen=True)
class RiskLimits:
    max_weight: float = 0.40        # largest weight in any one asset
    max_gross_exposure: float = 1.0  # sum of weights; 1.0 = fully invested, no leverage
    max_drawdown: float = 0.15      # loss from peak equity that engages the kill switch
    max_daily_loss: float = 0.04    # one-day loss that freezes trading for that day
    min_trade_value: float = 25.0   # rebalancing trades smaller than this are skipped


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///data/service/trading.db"
    tickers: Tuple[str, ...] = tuple(get_tickers())
    strategies: Tuple[str, ...] = ("equal_weight", "risk_parity", "momentum_top3")
    initial_cash: float = 100_000.0
    fee_rate: float = 0.001
    slippage: float = 0.0002
    history_days: int = 300         # trading days of prices each decision may look at
    risk: RiskLimits = RiskLimits()
    api_token: Optional[str] = None

    @classmethod
    def from_env(cls, env=None) -> "Settings":
        env = os.environ if env is None else env

        def number(name, default):
            return float(env[name]) if name in env else default

        def names(name, default):
            return tuple(x.strip() for x in env[name].split(",") if x.strip()) if name in env else default

        base, limits = cls(), RiskLimits()
        return cls(
            database_url=env.get("TRADING_DATABASE_URL", base.database_url),
            tickers=names("TRADING_TICKERS", base.tickers),
            strategies=names("TRADING_STRATEGIES", base.strategies),
            initial_cash=number("TRADING_INITIAL_CASH", base.initial_cash),
            fee_rate=number("TRADING_FEE_RATE", base.fee_rate),
            slippage=number("TRADING_SLIPPAGE", base.slippage),
            risk=RiskLimits(
                max_weight=number("TRADING_MAX_WEIGHT", limits.max_weight),
                max_gross_exposure=number("TRADING_MAX_GROSS", limits.max_gross_exposure),
                max_drawdown=number("TRADING_MAX_DRAWDOWN", limits.max_drawdown),
                max_daily_loss=number("TRADING_MAX_DAILY_LOSS", limits.max_daily_loss),
                min_trade_value=number("TRADING_MIN_TRADE_VALUE", limits.min_trade_value),
            ),
            api_token=env.get("TRADING_API_TOKEN") or None,
        )
