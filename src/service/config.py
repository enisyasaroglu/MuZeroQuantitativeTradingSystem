"""
Service settings and portfolio configuration.

Two levels:

* `Settings` (environment variables) say how the service runs: database,
  universe, API token, and which portfolios to create on first start.
* `PortfolioConfig` (stored in the database, one per portfolio) says how a
  portfolio trades: strategy, money, costs and risk rules. Portfolios are
  created and edited through the API or dashboard; risk changes are audited.

Environment variables:

    TRADING_DATABASE_URL   sqlite:///data/service/trading.db
                           (postgresql+psycopg://user:pass@host/db in Docker or AWS)
    TRADING_TICKERS        SPY,EFA,EEM,IEF,TLT,GLD
    TRADING_STRATEGIES     portfolios created on first start, one per strategy
    TRADING_INITIAL_CASH   100000
    TRADING_FEE_RATE       0.001     (0.1% of traded value)
    TRADING_SLIPPAGE       0.0002    (2 bp worse than the close)
    TRADING_API_TOKEN      required for API calls that change state;
                           if unset, those calls are refused
"""

import os
import re
from dataclasses import asdict, dataclass, field, fields, replace
from typing import Dict, Optional, Tuple

from src.pipeline.asset_registry import get_tickers

PORTFOLIO_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{1,62}$")
# When an order decided at day d's close is filled:
#   next_close  at the next session's close (realistic: an order needs time to reach the market)
#   same_close  at d's own close (optimistic; what portfolios created before this option did)
EXECUTION_MODES = ("next_close", "same_close")
# How often a portfolio rebalances to its targets: every session, or on the
# first session of each week or month. Forced changes (kill switch,
# drawdown, stop-loss) trade on any day.
REBALANCE_FREQUENCIES = ("daily", "weekly", "monthly")
# Where orders go: the service's own simulator, or Alpaca's paper-trading
# account (src/service/alpaca.py; at most one active portfolio).
BROKERS = ("simulated", "alpaca_paper")


@dataclass(frozen=True)
class RiskLimits:
    """Pre-trade rules, applied in the order listed in src/service/risk.py, and
    the rebalancing rules (schedule and band) applied after them in daily.py."""

    max_weight: float = 0.40          # largest weight in any one asset
    max_gross_exposure: float = 1.0   # sum of weights; 1.0 = fully invested, no leverage
    max_drawdown: float = 0.15        # loss from peak equity that engages the kill switch
    max_daily_loss: float = 0.04      # one-day loss that freezes trading for that day
    min_trade_value: float = 25.0     # rebalancing trades smaller than this are skipped
    class_limits: Dict[str, float] = field(default_factory=dict)  # e.g. {"equity": 0.7}
    target_volatility: Optional[float] = None  # annual; scale exposure down to aim at it
    stop_loss: Optional[float] = None          # trailing stop per position, e.g. 0.10
    stop_cooldown_days: int = 10               # trading days an asset stays out after a stop
    rebalance_band: float = 0.0       # skip rebalancing while no weight is this far off target
    rebalance_frequency: str = "daily"  # daily, weekly or monthly (first session of the period)

    def validate(self) -> "RiskLimits":
        fractions = {"max_weight": self.max_weight, "max_drawdown": self.max_drawdown,
                     "max_daily_loss": self.max_daily_loss, "rebalance_band": self.rebalance_band}
        for name, value in fractions.items():
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1, got {value}")
        if not 0.0 < self.max_gross_exposure <= 1.0:
            raise ValueError("max_gross_exposure must be in (0, 1]: the service does not use leverage")
        if self.min_trade_value < 0 or self.stop_cooldown_days < 0:
            raise ValueError("min_trade_value and stop_cooldown_days cannot be negative")
        for name, value in (("target_volatility", self.target_volatility), ("stop_loss", self.stop_loss)):
            if value is not None and not 0.0 < value < 1.0:
                raise ValueError(f"{name} must be between 0 and 1 (or empty), got {value}")
        for asset_class, limit in self.class_limits.items():
            if not 0.0 <= limit <= 1.0:
                raise ValueError(f"class limit for {asset_class} must be between 0 and 1")
        if self.rebalance_frequency not in REBALANCE_FREQUENCIES:
            raise ValueError(f"rebalance_frequency must be one of {REBALANCE_FREQUENCIES}, "
                             f"got {self.rebalance_frequency!r}")
        return self


@dataclass(frozen=True)
class AppSettings:
    """Settings changed from the dashboard's Settings page, stored in the database.

    `auto_trading` runs the daily trade inside the API server (`serve`)
    every `check_minutes`; the rest are what a new portfolio starts with.
    Changing them never changes an existing portfolio."""

    auto_trading: bool = False
    check_minutes: int = 30
    initial_cash: float = 100_000.0
    fee_rate: float = 0.001
    slippage: float = 0.0002
    execution: str = "next_close"
    risk: RiskLimits = RiskLimits()

    def validate(self) -> "AppSettings":
        if not 5 <= self.check_minutes <= 1440:
            raise ValueError("check_minutes must be between 5 and 1440")
        if self.initial_cash <= 0:
            raise ValueError("initial_cash must be positive")
        if not 0 <= self.fee_rate < 0.05 or not 0 <= self.slippage < 0.05:
            raise ValueError("fee_rate and slippage must be between 0 and 5%")
        if self.execution not in EXECUTION_MODES:
            raise ValueError(f"execution must be one of {EXECUTION_MODES}, got {self.execution!r}")
        self.risk.validate()
        return self

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, record: dict) -> "AppSettings":
        known = {f.name for f in fields(cls)} - {"risk"}
        risk_fields = {f.name for f in fields(RiskLimits)}
        risk = RiskLimits(**{k: v for k, v in (record.get("risk") or {}).items() if k in risk_fields})
        return cls(**{k: v for k, v in record.items() if k in known}, risk=risk)


@dataclass(frozen=True)
class PortfolioConfig:
    """How one portfolio trades. Strategy, money and costs are fixed at creation;
    risk limits can be changed later (each change is recorded)."""

    strategy: str
    initial_cash: float = 100_000.0
    fee_rate: float = 0.001
    slippage: float = 0.0002
    tickers: Tuple[str, ...] = tuple(get_tickers())
    risk: RiskLimits = RiskLimits()
    execution: str = "next_close"
    strategy_params: Dict[str, float] = field(default_factory=dict)  # a built-in strategy's settings
    broker: str = "simulated"
    name: str = ""  # what the app shows; empty shows the portfolio id. Can be changed later.

    FIXED = ("strategy", "strategy_params", "initial_cash", "fee_rate", "slippage", "tickers", "execution",
             "broker")

    def to_dict(self) -> dict:
        record = asdict(self)
        record["tickers"] = list(self.tickers)
        return record

    @classmethod
    def from_dict(cls, record: dict) -> "PortfolioConfig":
        known = {f.name for f in fields(RiskLimits)}
        risk = RiskLimits(**{k: v for k, v in record.get("risk", {}).items() if k in known})
        return cls(strategy=record["strategy"], initial_cash=float(record["initial_cash"]),
                   fee_rate=float(record["fee_rate"]), slippage=float(record["slippage"]),
                   tickers=tuple(record["tickers"]), risk=risk,
                   # Records written before the option existed were filled at the same close.
                   execution=record.get("execution", "same_close"),
                   strategy_params=dict(record.get("strategy_params") or {}),
                   broker=record.get("broker", "simulated"), name=record.get("name", ""))

    def pinned(self, store=None) -> "PortfolioConfig":
        """The same config with every built-in setting written out, defaults
        included, so a later change to a default never changes what an
        existing portfolio or saved backtest trades."""
        from src.service.strategies import BUILT_IN, canonical_name, get_strategy, learned_strategies

        if canonical_name(self.strategy) not in BUILT_IN and self.strategy not in learned_strategies():
            return self
        return replace(self, strategy_params=get_strategy(self.strategy, store, self.strategy_params).params)

    def validate(self, store=None) -> "PortfolioConfig":
        from src.service.strategies import get_strategy
        from src.service.universe import is_known

        strategy = get_strategy(self.strategy, store, self.strategy_params)
        required = getattr(strategy, "required_tickers", None)
        if required and set(self.tickers) != set(required):
            raise ValueError(f"{self.strategy} trades exactly {list(required)}; "
                             f"this portfolio has {list(self.tickers)}")
        missing = sorted(set(getattr(strategy, "needs_tickers", ())) - set(self.tickers))
        if missing:
            raise ValueError(f"{self.strategy} needs {missing} among the portfolio's assets")
        unknown = [t for t in self.tickers if not is_known(t)]
        if unknown:
            raise ValueError(f"Unknown tickers: {unknown}")
        if self.initial_cash <= 0:
            raise ValueError("initial_cash must be positive")
        if not 0 <= self.fee_rate < 0.05 or not 0 <= self.slippage < 0.05:
            raise ValueError("fee_rate and slippage must be between 0 and 5%")
        if not self.tickers:
            raise ValueError("a portfolio needs at least one ticker")
        if self.execution not in EXECUTION_MODES:
            raise ValueError(f"execution must be one of {EXECUTION_MODES}, got {self.execution!r}")
        if self.broker not in BROKERS:
            raise ValueError(f"broker must be one of {BROKERS}, got {self.broker!r}")
        if self.broker == "alpaca_paper" and self.execution != "next_close":
            raise ValueError("an Alpaca paper portfolio fills its orders on the next session (execution next_close)")
        self.risk.validate()
        return self


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///data/service/trading.db"
    tickers: Tuple[str, ...] = tuple(get_tickers())
    strategies: Tuple[str, ...] = ("muzero", "equal_weight", "risk_parity", "momentum_top3")
    initial_cash: float = 100_000.0
    fee_rate: float = 0.001
    slippage: float = 0.0002
    history_days: int = 300         # trading days of prices each decision may look at
    risk: RiskLimits = RiskLimits()
    api_token: Optional[str] = None
    backup_dir: Optional[str] = None  # daily backups go here (backup.py); None: none taken

    def default_portfolio(self, strategy: str) -> PortfolioConfig:
        return PortfolioConfig(strategy=strategy, initial_cash=self.initial_cash, fee_rate=self.fee_rate,
                               slippage=self.slippage, tickers=self.tickers, risk=self.risk)

    def default_portfolios(self) -> Dict[str, PortfolioConfig]:
        """Portfolios created on first start: one per strategy, plus a managed
        momentum portfolio that shows every risk rule at work."""
        portfolios = {name: self.default_portfolio(name) for name in self.strategies}
        if "momentum_top3" in self.strategies:
            managed = replace(self.risk, class_limits={"equity": 0.7}, target_volatility=0.10,
                              stop_loss=0.08, rebalance_band=0.05)
            portfolios["momentum_managed"] = replace(self.default_portfolio("momentum_top3"), risk=managed)
        return portfolios

    def backup_folder(self) -> str:
        """backup_dir, or `backups` beside a SQLite file, so that two databases never share a folder."""
        path = self.database_url.removeprefix("sqlite:///")
        beside = os.path.dirname(path) if path != self.database_url else "data/service"
        return self.backup_dir or os.path.join(beside, "backups")

    @classmethod
    def from_env(cls, env=None) -> "Settings":
        env = os.environ if env is None else env

        def number(name, default):
            return float(env[name]) if name in env else default

        def names(name, default):
            return tuple(x.strip() for x in env[name].split(",") if x.strip()) if name in env else default

        base = cls()
        settings = cls(
            database_url=env.get("TRADING_DATABASE_URL", base.database_url),
            tickers=names("TRADING_TICKERS", base.tickers),
            strategies=names("TRADING_STRATEGIES", base.strategies),
            initial_cash=number("TRADING_INITIAL_CASH", base.initial_cash),
            fee_rate=number("TRADING_FEE_RATE", base.fee_rate),
            slippage=number("TRADING_SLIPPAGE", base.slippage),
            api_token=env.get("TRADING_API_TOKEN") or None,
            backup_dir=env.get("TRADING_BACKUP_DIR") or None,
        )
        # Set but empty: no automatic backups.
        return settings if "TRADING_BACKUP_DIR" in env else replace(settings, backup_dir=settings.backup_folder())
