"""
REST API for the trading service, and the web front end.

Reads are open (paper money; the API is meant to sit on localhost or
behind a login proxy). Every call that changes something needs
`Authorization: Bearer <token>` matching TRADING_API_TOKEN; with no token
configured, those calls are refused.

Portfolios
    GET    /api/portfolios                       all portfolios, configuration and headline metrics
    POST   /api/portfolios                       create one                                  (token)
    GET    /api/portfolios/{id}                  one portfolio
    PUT    /api/portfolios/{id}/risk             change risk limits, audited                 (token)
    POST   /api/auth/login                       sign in: a session token for the Authorization header
    POST   /api/auth/logout                      end this session                                (signed in)
    GET    /api/auth/me                          the signed-in account                           (signed in)
    PUT    /api/auth/me                          change your name and time zone                  (signed in)
    PUT    /api/auth/password                    change your password                            (signed in)
    GET    /api/users                            accounts                                        (admin)
    POST   /api/users                            add an account                                  (admin)
    DELETE /api/users/{username}                 remove an account                               (admin)
    PUT    /api/portfolios/{id}/name             change the name shown, audited              (token)
    POST   /api/portfolios/{id}/active           pause or resume                             (token)
    POST   /api/portfolios/{id}/kill-switch      engage or release                           (token)
    POST   /api/kill-switch                      emergency stop: engage every portfolio's    (token)
    GET    /api/portfolios/{id}/equity | positions | targets | orders | risk-events | changes
    GET    /api/portfolios/{id}/risk             VaR, CVaR, beta, exposures, risk contributions
Strategies and backtests
    GET    /api/strategies                       catalogue (built-in and saved code), with the portfolios using each
    GET    /api/code-strategies                  strategies written in the Strategy Builder
    GET    /api/code-strategies/library          functions and templates for writing strategies
    GET    /api/code-strategies/{name}           code of the latest (or ?version=) version, and all versions
    POST   /api/code-strategies                  save a new version, after checking it runs     (token)
    PUT    /api/code-strategies/{name}/archived  archive or restore                             (token)
    DELETE /api/code-strategies/{name}           delete every version, if no portfolio uses it   (token)
    POST   /api/code-strategies/check            run code on the latest prices, without saving   (token)
    GET    /api/universe                         tradable assets
    POST   /api/backtests                        run and save a backtest                     (token)
    GET    /api/backtests, /api/backtests/{id}
Trade planner and journal (manual trades)
    GET    /api/trade-rules, PUT /api/trade-rules  your rules for manual trades            (PUT: token)
    POST   /api/trades/plan                      size a trade from its risk and check it against the rules
    GET    /api/trades                           the journal, with its statistics
    POST   /api/trades                           record a planned trade                      (token)
    POST   /api/trades/{id}/close                record its exit                             (token)
    DELETE /api/trades/{id}                                                                (token)
Valuation agent (research, not advice)
    GET    /api/valuation                        every stock's latest verdict (refresh: python -m src.service valuation)
    GET    /api/valuation/backtest               the historical long-short test's report (python -m src.service
                                                 valuation-backtest)
    GET    /api/baskets, /api/baskets/{id}       forward long-short baskets and how they've done (python -m
                                                 src.service basket)
    GET    /api/valuation/{ticker}               one stock's latest verdict with all its numbers, and its past verdicts
Market and alternative data (dashboard)
    GET    /api/market/snapshot                  latest quotes: indices, sectors, volatility, every tradable asset
    GET    /api/market/stream                    the same, pushed as server-sent events whenever it refreshes
    GET    /api/market/intraday                  today's 5-minute path of the main indices
    GET    /api/market/history/{symbol}?range=   OHLCV bars with every chart indicator (market.with_indicators)
    GET    /api/market/breadth                   advancers/decliners, % above moving averages, movers
    GET    /api/alt/macro                        FRED: rates, curve, credit, inflation, labour, sentiment, growth
    GET    /api/alt/news?symbol=                 headlines with a word-list tone score
    GET    /api/alt/outlooks                     banks' 2027 outlooks: forecasts, stances, themes, with links
Research (offline experiments: MuZero, PPO, SAC, baselines)
    GET    /api/research                         available result sets
    GET    /api/research/{dataset}/{cost}/{split}
    GET    /api/research/training                learning curves of the training runs
Operations
    GET    /health, /api/runs, /api/providers
    GET    /api/trading-record                   the last 20 sessions: traded on the day, filled in later, missing
    GET    /api/settings                         Settings page values, automatic-trading status
    PUT    /api/settings                         change them                                 (token)
    POST   /api/run-daily                        trade the latest finished session now       (token)
    GET    /api/broker                           the Alpaca paper account: configured, account, linked portfolio
"""

import asyncio
import glob
import hmac
import secrets
import json
import logging
import math
import os
import re
import threading
import time
from dataclasses import asdict, replace
from datetime import date, datetime, timezone
from typing import Callable, Dict, List, Literal, Optional

import numpy as np
import pandas as pd
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from src.service.analytics import (MIN_DAYS, TRADING_DAYS, expected_risk, performance, realised_risk, risk_free_daily,
                                   trading_activity)
from src.service.alternative import macro_snapshot
from src.service.backtest import BENCHMARK, BacktestError, grade, load_history, run_backtest
from src.service.evaluation import (STRATEGY_ONLY, EvaluationSpec, StrategySpec, evaluate, prepare,
                                    report_markdown)
from src.service.market import (INDICES, NAMES, RANGES, SECTORS, STOCKS, SYMBOL, VOLATILITY, LiveSource, QuoteHub,
                                TTLCache, breadth, headline_tone, with_indicators)
from src.service.market import performance as period_returns
from src.service import accounts
from src.service.code_strategy import NAME as STRATEGY_NAME
from src.service.code_strategy import StrategyCodeError, inspect_code, reference, run_sandbox
from src.service.luck import luck_check
from src.service.outlooks import snapshot as outlook_snapshot
from src.service.providers import provider_status
from src.service.strategy_library import TEMPLATES, describe_library
from src.service.baskets import performance as basket_performance
from src.service.baskets import tickers as basket_tickers
from src.service.baskets import window as basket_window
from src.service.trade_plan import Plan, PlanRequest, journal_stats, plan_trade, trade_pnl
from src.service.alpaca import KEY_ENV, SECRET_ENV, AlpacaPaper, in_order_window
from src.service.daily import session_due, trading_record, withdraw_buys
from src.service.config import AppSettings, PortfolioConfig, RiskLimits, Settings
from src.service.universe import ASSET_CLASSES, BY_TICKER, INSTRUMENTS
from src.service.universe import describe as describe_universe
from src.service.market_data import MarketData, last_finished_session
from src.service.risk_overview import overview as risk_overview
from src.service.store import Store
from src.service.strategies import BUILT_IN, all_strategies, canonical_name, describe, get_strategy
from src.utils.metrics import max_drawdown

log = logging.getLogger("trading.api")
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UI_DIR = os.environ.get("TRADING_UI_DIR", os.path.join(PROJECT_ROOT, "frontend", "dist"))
NAME = re.compile(r"^[a-z_]+$")


# ---------- request bodies ----------

class Body(BaseModel):
    """Numbers must be finite: Python's JSON reader accepts NaN, Infinity and 1e999. Bodies that change
    saved settings also refuse unknown fields (extra="forbid"), so a misspelt one is not ignored."""
    model_config = ConfigDict(allow_inf_nan=False)


def updated(current, body: Body):
    """`current` (a dataclass) with only the fields the request sent; the rest keep their values."""
    return replace(current, **body.model_dump(exclude_unset=True))


class RiskBody(Body, extra="forbid"):
    max_weight: float = Field(0.40, ge=0, le=1)
    max_gross_exposure: float = Field(1.0, gt=0, le=1)
    max_drawdown: float = Field(0.15, ge=0, le=1)
    max_daily_loss: float = Field(0.04, ge=0, le=1)
    min_trade_value: float = Field(25.0, ge=0)
    class_limits: Dict[str, float] = {}
    target_volatility: Optional[float] = Field(None, gt=0, lt=1)
    stop_loss: Optional[float] = Field(None, gt=0, lt=1)
    stop_cooldown_days: int = Field(10, ge=0, le=250)
    rebalance_band: float = Field(0.0, ge=0, le=1)
    rebalance_frequency: Literal["daily", "weekly", "monthly"] = "daily"

    def limits(self) -> RiskLimits:
        return RiskLimits(**self.model_dump()).validate()


class PortfolioBody(Body):
    portfolio_id: str
    strategy: str
    initial_cash: float = Field(100_000, gt=0)
    fee_rate: float = Field(0.001, ge=0, lt=0.05)
    slippage: float = Field(0.0002, ge=0, lt=0.05)
    tickers: Optional[List[str]] = None
    risk: RiskBody = RiskBody()
    execution: Literal["next_close", "same_close"] = "next_close"
    strategy_params: Dict[str, float] = {}
    broker: Literal["simulated", "alpaca_paper"] = "simulated"
    name: str = Field("", max_length=80)

    def config(self, settings: Settings) -> PortfolioConfig:
        return PortfolioConfig(strategy=self.strategy, initial_cash=self.initial_cash, fee_rate=self.fee_rate,
                               slippage=self.slippage, tickers=tuple(self.tickers or settings.tickers),
                               risk=self.risk.limits(), execution=self.execution,
                               strategy_params=self.strategy_params, broker=self.broker, name=self.name.strip())


class LoginBody(Body):
    username: str = Field(..., max_length=64)
    password: str = Field(..., max_length=256)


class ProfileBody(Body):
    display_name: str = Field(..., max_length=80)
    timezone: str = Field(..., max_length=64)


class PasswordBody(Body):
    current: str = Field(..., max_length=256)
    new: str = Field(..., max_length=256)


class NewUserBody(Body):
    username: str = Field(..., max_length=64)
    display_name: str = Field(..., max_length=80)
    password: str = Field(..., max_length=256)
    role: str = "trader"
    timezone: str = "America/New_York"


class ArchiveBody(Body):
    archived: bool


class NameBody(Body):
    name: str = Field(..., max_length=80)


class AppSettingsBody(Body, extra="forbid"):
    auto_trading: bool = False
    check_minutes: int = Field(30, ge=5, le=1440)
    initial_cash: float = Field(100_000, gt=0)
    fee_rate: float = Field(0.001, ge=0, lt=0.05)
    slippage: float = Field(0.0002, ge=0, lt=0.05)
    execution: Literal["next_close", "same_close"] = "next_close"
    risk: RiskBody = RiskBody()

    def changing(self, current: AppSettings) -> AppSettings:
        """`current` with only the settings, and risk limits, that the request sent."""
        sent = self.model_dump(exclude_unset=True, exclude={"risk"})
        return replace(current, **sent, risk=updated(current.risk, self.risk))


class RiskUpdate(Body, extra="forbid"):
    risk: RiskBody
    reason: str = Field(min_length=3, max_length=500)


class FlagBody(Body):
    reason: str = Field(min_length=3, max_length=500)


class KillSwitchBody(FlagBody):
    engaged: bool


class ActiveBody(FlagBody):
    active: bool


class CodeBody(Body):
    code: str = Field(min_length=1, max_length=50_000)
    tickers: List[str] = Field(min_length=1, max_length=150)


class SaveCodeBody(CodeBody):
    name: str
    description: str = Field("", max_length=1000)
    note: str = Field("", max_length=500)


class CheckCodeBody(CodeBody):
    days: int = Field(5, ge=1, le=20)


class EvaluationStrategyBody(Body):
    strategy: str
    params: Dict[str, float] = {}
    label: str = Field("", max_length=64)


class EvaluationBody(Body):
    name: str = Field("evaluation", min_length=1, max_length=128)
    strategies: List[EvaluationStrategyBody] = Field(min_length=1, max_length=8)
    start: date
    end: date
    tickers: Optional[List[str]] = None
    initial_cash: float = Field(100_000, gt=0)
    fee_rate: float = Field(0.001, ge=0, lt=0.05)
    slippage: float = Field(0.0002, ge=0, lt=0.05)
    execution: Literal["next_close", "same_close"] = "next_close"
    risk: Optional[RiskBody] = None  # None: the strategies alone, without portfolio safety rules
    # How often every strategy rebalances; overrides the one in `risk`, so it also applies without rules.
    rebalance_frequency: Optional[Literal["daily", "weekly", "monthly"]] = None
    window_months: int = 12
    train_months: int = 24
    cost_multipliers: List[float] = [0.0, 1.0, 2.0, 4.0]
    sensitivity: bool = True
    monte_carlo_paths: int = Field(2000, ge=0, le=20_000)  # 0: no Monte Carlo section

    def spec(self, settings: Settings) -> EvaluationSpec:
        risk = self.risk.limits() if self.risk is not None else STRATEGY_ONLY
        if self.rebalance_frequency:
            risk = replace(risk, rebalance_frequency=self.rebalance_frequency)
        extra = {"risk": risk} if risk != STRATEGY_ONLY else {}
        return EvaluationSpec(
            strategies=tuple(StrategySpec(s.strategy, dict(s.params), s.label) for s in self.strategies),
            start=self.start, end=self.end, tickers=tuple(self.tickers or settings.tickers),
            initial_cash=self.initial_cash, fee_rate=self.fee_rate, slippage=self.slippage,
            execution=self.execution, window_months=self.window_months, train_months=self.train_months,
            cost_multipliers=tuple(self.cost_multipliers), sensitivity=self.sensitivity,
            monte_carlo_paths=self.monte_carlo_paths, **extra)


class BacktestBody(Body):
    name: str = Field("backtest", min_length=1, max_length=128)
    start: date
    end: date
    strategy: str
    initial_cash: float = Field(100_000, gt=0)
    fee_rate: float = Field(0.001, ge=0, lt=0.05)
    slippage: float = Field(0.0002, ge=0, lt=0.05)
    tickers: Optional[List[str]] = None
    risk: RiskBody = RiskBody()
    execution: Literal["next_close", "same_close"] = "next_close"
    strategy_params: Dict[str, float] = {}


class PresetBody(Body):
    strategy: str
    params: Dict[str, float] = {}
    description: str = Field("", max_length=1000)


BACKTEST_REPORT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                               "docs", "evaluations", "valuation_long_short.report.json")
VALUATION_SUMMARY = ("earnings_yield", "fcf_yield", "ebit_ev", "momentum_12_1", "return_on_capital", "market_value")


class TradeRulesBody(Body, extra="forbid"):
    account_size: float = Field(10_000, gt=0)
    currency: str = Field("GBP", min_length=1, max_length=8)
    risk_per_trade: float = Field(0.01, gt=0, le=1)
    max_position: float = Field(0.10, gt=0, le=1)
    max_leverage: float = Field(1.0, ge=1, le=100)
    max_trades_per_week: int = Field(5, ge=1, le=500)
    daily_loss_limit: float = Field(0.03, gt=0, le=1)
    big_win: float = Field(0.05, gt=0, le=1)
    cooldown_days: int = Field(3, ge=0, le=90)
    min_reward_risk: float = Field(1.5, ge=0, le=20)


class TradePlanBody(Body):
    symbol: str = Field(min_length=1, max_length=32)
    direction: Literal["long", "short"] = "long"
    entry: float = Field(gt=0)
    stop: float = Field(gt=0)
    target: Optional[float] = Field(None, gt=0)
    leverage: float = Field(1.0, ge=1, le=100)
    risk_per_trade: Optional[float] = Field(None, gt=0, le=1)

    def request(self) -> PlanRequest:
        fields = self.model_dump(include=set(TradePlanBody.model_fields))
        return PlanRequest(**{**fields, "symbol": self.symbol.strip().upper()})


class TradeBody(TradePlanBody):
    reason: str = Field(min_length=3, max_length=2000)
    opened_on: Optional[date] = None


class TradeCloseBody(Body):
    exit_price: float = Field(gt=0)
    closed_on: Optional[date] = None
    fees: float = Field(0.0, ge=0)
    notes: Optional[str] = Field(None, max_length=2000)


# ---------- helpers ----------

def since(curve: list, initial: float, start: str) -> Optional[float]:
    """Return from the last equity before `start` (or the starting cash) to the latest."""
    if not curve:
        return None
    before = [row["equity"] for row in curve if row["date"] < start]
    return curve[-1]["equity"] / (before[-1] if before else initial) - 1.0


def period_returns_of(curve: list, initial: float) -> Dict[str, Optional[float]]:
    """Return over each dashboard period (trading days back, or the calendar year);
    None when the portfolio is younger than the period."""
    from src.service.market import PERIODS

    if not curve:
        return {key: None for key in [*PERIODS, "ytd"]}
    last = curve[-1]["equity"]
    out = {key: last / curve[-1 - days]["equity"] - 1.0 if len(curve) > days else None
           for key, days in PERIODS.items()}
    out["ytd"] = since(curve, initial, curve[-1]["date"][:4] + "-01-01")
    return out


def period_stats_of(curve: list, initial: float, risk_free=0.0) -> Dict[str, Optional[dict]]:
    """Profit, Sharpe and worst fall within each dashboard period; None when the portfolio is younger.
    Under a month of days (MIN_DAYS) a Sharpe is noise, so it is left out. `risk_free`: annual, one per day."""
    from src.service.market import PERIODS

    values = [initial] + [row["equity"] for row in curve]
    rates = np.broadcast_to(risk_free, len(curve))
    spans = {key: days if len(curve) > days else None for key, days in PERIODS.items()}
    spans["ytd"] = sum(row["date"] >= curve[-1]["date"][:4] + "-01-01" for row in curve) if curve else None
    out = {}
    for key, days in spans.items():
        if not days:
            out[key] = None
            continue
        part = values[-1 - days:]
        found = performance(part, rates[-days:])
        sharpe = found.get("sharpe") if days >= MIN_DAYS else None
        out[key] = {"pnl": part[-1] - part[0], "max_drawdown": float(max_drawdown(part)),
                    "sharpe": sharpe if sharpe is not None and math.isfinite(sharpe) else None}
    return out


def summarise(portfolio: dict, curve: list, rates: Optional[Callable] = None) -> dict:
    """`rates` fetches a FRED series; Sharpe and Sortino are then measured over the
    T-bill rate, as in backtests and evaluations (0% without it)."""
    values = [portfolio["initial_cash"]] + [row["equity"] for row in curve]
    risk_free = 0.0
    if rates is not None and curve:
        daily, _ = risk_free_daily(rates, pd.DatetimeIndex([row["date"] for row in curve]))
        risk_free = daily.to_numpy() * TRADING_DAYS
    live = [row for row in curve if row["source"] == "live"]
    config = json.loads(portfolio["config"])
    return {
        "portfolio_id": portfolio["portfolio_id"],
        "name": config.get("name") or portfolio["portfolio_id"],
        "scope": describe_universe(config.get("tickers", [])),
        "strategy": portfolio["strategy"],
        "active": bool(portfolio["active"]),
        "kill_switch": bool(portfolio["kill_switch"]),
        "kill_reason": portfolio["kill_reason"],
        "initial_cash": portfolio["initial_cash"],
        "config": config,
        "days": len(curve),
        "live_days": len(live),
        "live_since": live[0]["date"] if live else None,
        "last_date": curve[-1]["date"] if curve else None,
        "equity": values[-1],
        "cash": curve[-1]["cash"] if curve else portfolio["initial_cash"],
        "drawdown": curve[-1]["drawdown"] if curve else 0.0,
        "returns": period_returns_of(curve, portfolio["initial_cash"]),
        "period_stats": period_stats_of(curve, portfolio["initial_cash"], risk_free),
        # An undefined ratio (e.g. Sortino before any losing day) is sent as null: JSON has no NaN.
        **{k: v if math.isfinite(v) else None for k, v in performance(values, risk_free).items()},
    }


def _read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def research_sets(root: str) -> List[dict]:
    found = []
    for path in sorted(glob.glob(os.path.join(root, "docs", "results", "*.json"))):
        stem = os.path.basename(path)[:-5]
        match = re.match(r"^(base|extended|multi_asset)_([a-z]+)_(val|test)$", stem)
        if match:
            found.append({"dataset": match[1], "cost_profile": match[2], "split": match[3]})
    return found


def research_curves(root: str, dataset: str, cost: str, split: str) -> Dict[str, list]:
    """Equity curves (growth of 1) per strategy; learning agents seed-averaged."""
    folder = os.path.join(root, "logs", "evaluation", "final", dataset, cost, split)
    per_name: Dict[str, list] = {}
    dates: Dict[str, list] = {}
    for record in sorted(glob.glob(os.path.join(folder, "seed*", f"{split}_*_run.json"))):
        name = _read_json(record)["agent"]
        frame = pd.read_csv(record.replace("_run.json", "_equity.csv"))
        values = frame["portfolio_value"].to_numpy()
        per_name.setdefault(name, []).append(values / values[0])
        dates[name] = list(frame["date"].astype(str))
    curves = {}
    for name, runs in per_name.items():
        if len(runs) > 1:  # several seeds: average the daily returns
            returns = np.mean([np.diff(r) / r[:-1] for r in runs], axis=0)
            growth = np.concatenate([[1.0], np.cumprod(1 + returns)])
        else:
            growth = runs[0]
        curves[name] = [{"date": d, "value": float(v)} for d, v in zip(dates[name], growth)]
    return curves


def training_runs(root: str) -> List[dict]:
    runs = []
    for path in sorted(glob.glob(os.path.join(root, "runs", "final", "*", "training_history.csv"))):
        run = os.path.basename(os.path.dirname(path))
        match = re.match(r"^(?:(extended|multi_asset)_)?(muzero|ppo|sac)_seed(\d+)$", run)
        if not match:
            continue
        frame = pd.read_csv(path)
        if frame.empty:
            continue
        smooth = frame["pnl_pct"].rolling(20, min_periods=1).mean()
        step = max(1, len(frame) // 200)
        runs.append({
            "run": run, "dataset": match[1] or "base", "agent": match[2], "seed": int(match[3]),
            "episodes": int(frame["cycle"].iloc[-1]), "planned": 500,
            "curve": [{"episode": int(e), "pnl_pct": float(p)}
                      for e, p in zip(frame["cycle"].iloc[::step], smooth.iloc[::step])],
            "last_policy_loss": float(frame["policy_loss"].iloc[-1]),
            "last_value_loss": float(frame["value_loss"].iloc[-1]),
        })
    return runs


# ---------- application ----------

GROUPS = {"indices": [s for s, _ in INDICES], "sectors": [s for s, _ in SECTORS],
          "volatility": [s for s, _ in VOLATILITY]}


def create_app(store: Store, settings: Settings, market_data: Optional[MarketData] = None,
               research_root: str = PROJECT_ROOT, ui_dir: str = UI_DIR, live: Optional[LiveSource] = None,
               fred: Optional[Callable] = None, alpaca: Optional[AlpacaPaper] = None,
               autotrader=None, alerts=None) -> FastAPI:
    """`alpaca`: the paper account, if its keys are set. `autotrader`: an AutoTrader to run
    daily trading in a background thread while the server runs (serve passes one; tests don't)."""
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(_app):
        if autotrader is not None:
            autotrader.start()
        yield
        if autotrader is not None:
            autotrader.stop()

    app = FastAPI(title="Trading service", version="2.0", lifespan=lifespan,
                  description="Paper-trading portfolios, risk management, backtests and research results.")

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request, exc: RequestValidationError):
        """FastAPI's 422 without the rejected input: JSON has no NaN or infinity to repeat it with."""
        return JSONResponse({"detail": [{k: e[k] for k in ("type", "loc", "msg")} for e in exc.errors()]}, 422)

    def portfolio_or_404(portfolio_id: str) -> dict:
        row = store.portfolio(portfolio_id)
        if row is None:
            raise HTTPException(404, f"No portfolio {portfolio_id!r}")
        return row

    def identify(authorization: Optional[str]) -> Optional[dict]:
        """Who sends a request: a signed-in account, the API token (acts as an admin), or nobody."""
        if not authorization or not authorization.startswith("Bearer "):
            return None
        token = authorization[len("Bearer "):]
        if settings.api_token and hmac.compare_digest(token, settings.api_token):
            return {"username": None, "role": "admin", "display_name": "API token"}
        return store.session_user(accounts.token_hash(token))

    def require_token(authorization: Optional[str] = Header(default=None)) -> dict:
        """Changes need a signed-in account or the API token."""
        who = identify(authorization)
        if who is None:
            if not settings.api_token and not store.list_users():
                raise HTTPException(403, "Changes are disabled: there are no accounts and TRADING_API_TOKEN is "
                                         "not set on the server")
            raise HTTPException(401, "Sign in to make changes")
        return who

    def require_admin(who: dict = Depends(require_token)) -> dict:
        if who["role"] != "admin":
            raise HTTPException(403, "Only an admin can manage accounts")
        return who

    def require_account(who: dict = Depends(require_token)) -> dict:
        if who["username"] is None:
            raise HTTPException(400, "The API token is not an account: sign in instead")
        return who

    # ----- accounts -----

    @app.post("/api/auth/login")
    def login(body: LoginBody):
        user = store.user(body.username.strip().lower())
        # The same answer and about the same time for an unknown name and a wrong password.
        stored = user["password_hash"] if user else accounts.hash_password(secrets.token_hex(8))
        if not accounts.check_password(body.password, stored) or user is None:
            raise HTTPException(401, "Wrong username or password")
        token = accounts.new_session_token()
        store.add_session(accounts.token_hash(token), user["username"], accounts.session_expiry())
        return {"token": token, "user": accounts.public(user)}

    @app.post("/api/auth/logout", status_code=204)
    def logout(authorization: Optional[str] = Header(default=None)):
        if authorization and authorization.startswith("Bearer "):
            store.end_session(accounts.token_hash(authorization[len("Bearer "):]))

    @app.get("/api/auth/me")
    def me(who: dict = Depends(require_account)):
        return accounts.public(who)

    @app.put("/api/auth/me")
    def update_me(body: ProfileBody, who: dict = Depends(require_account)):
        try:
            accounts.validate(display_name=body.display_name, tz=body.timezone)
        except ValueError as exc:
            invalid(exc)
        store.update_user(who["username"], display_name=body.display_name.strip(), timezone=body.timezone)
        return accounts.public(store.user(who["username"]))

    @app.put("/api/auth/password", status_code=204)
    def change_password(body: PasswordBody, who: dict = Depends(require_account),
                        authorization: str = Header()):
        """Signs out the account's other sessions; the one making the change stays signed in."""
        if not accounts.check_password(body.current, store.user(who["username"])["password_hash"]):
            raise HTTPException(401, "The current password is wrong")
        try:
            accounts.validate(password=body.new)
        except ValueError as exc:
            invalid(exc)
        store.change_password(who["username"], accounts.hash_password(body.new),
                              keep_session=accounts.token_hash(authorization[len("Bearer "):]))

    @app.get("/api/users", dependencies=[Depends(require_admin)])
    def list_users():
        return [accounts.public(u) for u in store.list_users()]

    @app.post("/api/users", status_code=201, dependencies=[Depends(require_admin)])
    def add_user(body: NewUserBody):
        username = body.username.strip().lower()
        try:
            accounts.validate(username=username, password=body.password, role=body.role,
                              display_name=body.display_name, tz=body.timezone)
            store.create_user(username, body.display_name.strip(), accounts.hash_password(body.password),
                              body.role, body.timezone)
        except ValueError as exc:
            invalid(exc)
        return accounts.public(store.user(username))

    @app.delete("/api/users/{username}", status_code=204)
    def remove_user(username: str, who: dict = Depends(require_admin)):
        user = store.user(username)
        if user is None:
            raise HTTPException(404, f"No account {username!r}")
        if username == who["username"]:
            invalid(ValueError("You cannot remove your own account"))
        if user["role"] == "admin" and sum(u["role"] == "admin" for u in store.list_users()) == 1:
            invalid(ValueError("The last admin cannot be removed"))
        store.delete_user(username)

    def invalid(exc: Exception):
        raise HTTPException(422, str(exc))

    # ----- operations -----

    @app.get("/health")
    def health():
        try:
            database_ok, newest = store.ping(), store.newest_day()
        except Exception:
            database_ok, newest = False, None
        now = datetime.now(timezone.utc)
        expected = last_finished_session(now)
        stale = newest is None or date.fromisoformat(newest) < session_due(now)
        return {"status": "ok" if database_ok and not stale else "degraded", "database": database_ok,
                "last_trading_day": newest, "expected_trading_day": expected.isoformat(), "stale": stale,
                "writes_enabled": bool(settings.api_token) or bool(store.list_users()),
                "accounts": len(store.list_users())}

    @app.get("/api/providers")
    def providers():
        return provider_status()

    # ----- settings, automatic trading, broker -----

    def alpaca_portfolio() -> Optional[str]:
        linked = [p["portfolio_id"] for p in store.list_portfolios(active_only=True)
                  if store.portfolio_config(p["portfolio_id"]).broker == "alpaca_paper"]
        return linked[0] if linked else None

    def alpaca_ready_for_new_portfolio() -> float:
        """Check a portfolio can be linked to the paper account; return the account's equity,
        which becomes the portfolio's starting cash. Raises ValueError (422) otherwise."""
        if alpaca is None:
            raise ValueError(f"The Alpaca paper account is not configured: set {KEY_ENV} and {SECRET_ENV} "
                             "on the server and restart it")
        if alpaca_portfolio() is not None:
            raise ValueError(f"Portfolio {alpaca_portfolio()!r} already uses the paper account; pause it first")
        try:
            account, held = alpaca.account(), alpaca.positions()
        except Exception as exc:
            raise ValueError(str(exc)) from exc
        if account["trading_blocked"]:
            raise ValueError("The Alpaca paper account is blocked from trading")
        if held:
            raise ValueError(f"The paper account already holds {sorted(held)}; reset it on Alpaca's dashboard "
                             "so the portfolio starts flat")
        return account["equity"]

    @app.get("/api/settings")
    def get_settings():
        return {"settings": store.app_settings().to_dict(),
                "auto_trader": None if autotrader is None else autotrader.status,
                "auto_trader_available": autotrader is not None}

    @app.put("/api/settings", dependencies=[Depends(require_token)])
    def put_settings(body: AppSettingsBody):
        try:
            store.save_app_settings(body.changing(store.app_settings()))
        except ValueError as exc:
            invalid(exc)
        return get_settings()

    @app.post("/api/run-daily", dependencies=[Depends(require_token)])
    def run_daily_now():
        if autotrader is None:
            raise HTTPException(409, "This server does not run trading; use `python -m src.service run-daily`")
        try:
            return [r.__dict__ for r in autotrader.run_once()]
        except RuntimeError as exc:
            raise HTTPException(409, str(exc))
        except Exception as exc:
            raise HTTPException(502, f"The daily run failed: {type(exc).__name__}: {exc}")

    @app.get("/api/alerts")
    def alert_status():
        if alerts is None:
            return {"channels": {"telegram": False, "email": False}, "recent": store.recent_alerts(30)}
        return alerts.status()

    @app.post("/api/alerts/test", dependencies=[Depends(require_token)])
    def alert_test():
        if alerts is None or not alerts.channels:
            raise HTTPException(409, "No alert channel is configured: set the Telegram or email variables "
                                     "(see .env.example) and restart the server")
        return alerts.send("test", "Test alert from the trading service",
                           "If you can read this, alerts reach you here.")

    @app.get("/api/broker")
    def broker_status():
        status = {"configured": alpaca is not None, "portfolio": alpaca_portfolio(), "account": None,
                  "error": None, "order_window_open": in_order_window(datetime.now(timezone.utc)),
                  "keys": [KEY_ENV, SECRET_ENV]}
        if alpaca is not None:
            try:
                status["account"] = alpaca.account()
            except Exception as exc:
                status["error"] = str(exc)
        return status

    @app.get("/api/runs")
    def recent_runs(limit: int = 50):
        return store.recent_runs(min(max(limit, 1), 500))

    @app.get("/api/trading-record")
    def daily_record():
        """The last 20 sessions, and whether anything stops the next one from being traded."""
        return {"days": trading_record(store, datetime.now(timezone.utc)),
                "automatic": autotrader is not None and store.app_settings().auto_trading,
                "error": None if autotrader is None else autotrader.status["last_error"]}

    # ----- portfolios -----

    rate_cache = TTLCache()
    rate_failure = {"at": None, "error": ""}

    def tbill(series_id: str, start: str, end: str) -> pd.Series:
        """The whole T-bill history, fetched at most every 6 hours, then cut to the range asked for.
        A failed download is remembered for 10 minutes, so an outage does not make every page
        retry it (Sharpe then falls back to 0%)."""
        if fred is None:
            raise RuntimeError("no FRED source configured")
        if rate_failure["at"] is not None and time.monotonic() - rate_failure["at"] < 600:
            raise RuntimeError(rate_failure["error"])
        try:
            full = rate_cache.get("tbill", 6 * 3600,
                                  lambda: fred(series_id, "2000-01-01", date.today().isoformat()))
        except Exception as exc:
            rate_failure.update(at=time.monotonic(), error=f"T-bill download failed: {exc}")
            raise
        rate_failure["at"] = None
        return full.loc[start:end]

    rates = tbill if fred is not None else None

    @app.get("/api/portfolios")
    def list_portfolios():
        return [summarise(p, store.equity_curve(p["portfolio_id"]), rates) for p in store.list_portfolios()]

    @app.post("/api/portfolios", status_code=201, dependencies=[Depends(require_token)])
    def create_portfolio(body: PortfolioBody):
        try:
            config = body.config(settings)
            if config.broker == "alpaca_paper":
                config = replace(config, initial_cash=alpaca_ready_for_new_portfolio())
            store.create_portfolio(body.portfolio_id, config)
        except ValueError as exc:
            invalid(exc)
        return summarise(portfolio_or_404(body.portfolio_id), [])

    @app.get("/api/luck-check")
    def portfolio_luck():
        """Could luck alone explain the best portfolio, given every one tried (paused ones too)? See luck.py."""
        curves = {}
        for portfolio in store.list_portfolios():
            rows = store.equity_curve(portfolio["portfolio_id"])
            if rows:
                curves[portfolio["portfolio_id"]] = pd.Series(
                    [r["equity"] for r in rows], index=pd.to_datetime([r["date"] for r in rows]))
        if not curves:
            return None
        first, last = min(c.index[0] for c in curves.values()), max(c.index[-1] for c in curves.values())
        spy = store.load_prices([BENCHMARK], first.date().isoformat(), last.date().isoformat())[0][BENCHMARK].dropna()
        if spy.empty:
            return None
        return luck_check(curves, spy, risk_free_daily(rates, spy.index)[0])

    @app.get("/api/portfolios/{portfolio_id}")
    def get_portfolio(portfolio_id: str):
        return summarise(portfolio_or_404(portfolio_id), store.equity_curve(portfolio_id), rates)

    @app.put("/api/portfolios/{portfolio_id}/risk", dependencies=[Depends(require_token)])
    def update_risk(portfolio_id: str, body: RiskUpdate):
        portfolio_or_404(portfolio_id)
        try:
            store.update_risk(portfolio_id, lambda now: updated(now, body.risk), body.reason)
        except ValueError as exc:
            invalid(exc)
        return get_portfolio(portfolio_id)

    @app.put("/api/portfolios/{portfolio_id}/name", dependencies=[Depends(require_token)])
    def rename_portfolio(portfolio_id: str, body: NameBody):
        portfolio_or_404(portfolio_id)
        try:
            store.rename_portfolio(portfolio_id, body.name)
        except ValueError as exc:
            invalid(exc)
        return get_portfolio(portfolio_id)

    @app.post("/api/portfolios/{portfolio_id}/active", dependencies=[Depends(require_token)])
    def set_active(portfolio_id: str, body: ActiveBody):
        portfolio_or_404(portfolio_id)
        linked = alpaca_portfolio()
        if (body.active and store.portfolio_config(portfolio_id).broker == "alpaca_paper"
                and linked not in (None, portfolio_id)):
            raise HTTPException(409, f"Portfolio {linked!r} already uses the paper account; pause it first")
        store.set_active(portfolio_id, body.active, body.reason)
        return get_portfolio(portfolio_id)

    @app.post("/api/kill-switch", dependencies=[Depends(require_token)])
    def emergency_stop(body: FlagBody):
        """Engage every portfolio's kill switch, active ones first, then cancel the buys already sent
        to Alpaca. One failure does not stop the rest. Portfolios stopped earlier keep their reason,
        but their buys are tried again."""
        stopped, failed = [], []
        for p in sorted(store.list_portfolios(), key=lambda p: not p["active"]):
            if p["kill_switch"]:
                continue
            try:
                store.set_kill_switch(p["portfolio_id"], True, body.reason)
                stopped.append(p["portfolio_id"])
            except Exception as exc:
                log.exception("emergency stop: %s was not stopped", p["portfolio_id"])
                failed.append({"portfolio_id": p["portfolio_id"], "error": str(exc).split("\n")[0]})
        for p in store.list_portfolios():  # after every switch is on: an Alpaca outage takes long to give up
            if not p["kill_switch"]:
                continue
            try:
                withdraw_buys(store, p["portfolio_id"], alpaca)
            except Exception as exc:
                stopped = [pid for pid in stopped if pid != p["portfolio_id"]]
                failed.append({"portfolio_id": p["portfolio_id"], "error": str(exc)})
        return {"stopped": stopped, "failed": failed}

    @app.post("/api/portfolios/{portfolio_id}/kill-switch", dependencies=[Depends(require_token)])
    def kill_switch(portfolio_id: str, body: KillSwitchBody):
        portfolio_or_404(portfolio_id)
        store.set_kill_switch(portfolio_id, body.engaged, body.reason)
        if body.engaged:
            try:
                withdraw_buys(store, portfolio_id, alpaca)
            except RuntimeError as exc:
                raise HTTPException(502, str(exc)) from exc
        return get_portfolio(portfolio_id)

    @app.get("/api/portfolios/{portfolio_id}/equity")
    def equity_curve(portfolio_id: str):
        portfolio_or_404(portfolio_id)
        return store.equity_curve(portfolio_id)

    @app.get("/api/portfolios/{portfolio_id}/positions")
    def latest_positions(portfolio_id: str):
        portfolio_or_404(portfolio_id)
        return store.latest_positions(portfolio_id)

    @app.get("/api/portfolios/{portfolio_id}/targets")
    def latest_targets(portfolio_id: str):
        portfolio_or_404(portfolio_id)
        return store.latest_targets(portfolio_id)

    @app.get("/api/portfolios/{portfolio_id}/orders")
    def recent_orders(portfolio_id: str, limit: int = 50):
        portfolio_or_404(portfolio_id)
        return store.recent_orders(portfolio_id, min(max(limit, 1), 1000))

    @app.get("/api/portfolios/{portfolio_id}/risk-events")
    def recent_risk_events(portfolio_id: str, limit: int = 50):
        portfolio_or_404(portfolio_id)
        return store.recent_risk_events(portfolio_id, min(max(limit, 1), 1000))

    @app.get("/api/portfolios/{portfolio_id}/changes")
    def changes(portfolio_id: str):
        portfolio_or_404(portfolio_id)
        return store.changes(portfolio_id)

    @app.get("/api/portfolios/{portfolio_id}/risk")
    def risk(portfolio_id: str):
        portfolio_or_404(portfolio_id)
        config = store.portfolio_config(portfolio_id)
        curve = store.equity_curve(portfolio_id)
        tickers = list(dict.fromkeys(list(config.tickers) + ["SPY"]))
        start = curve[0]["date"] if curve else date.today().isoformat()
        end = curve[-1]["date"] if curve else date.today().isoformat()
        lookback_start = (pd.Timestamp(start) - pd.Timedelta(days=120)).date().isoformat()
        adjusted, _ = store.load_prices(tickers, lookback_start, end)
        benchmark = adjusted["SPY"].dropna() if "SPY" in adjusted else None
        positions = store.latest_positions(portfolio_id)
        equity_now = curve[-1]["equity"] if curve else config.initial_cash
        weights = {p["symbol"]: p["value"] / equity_now for p in positions}
        held_prices = adjusted[[s for s in config.tickers if s in adjusted]].dropna()
        risk_free, missing = risk_free_daily(rates, pd.DatetimeIndex([row["date"] for row in curve])) \
            if rates is not None and curve else (None, None)
        return {"realised": realised_risk(curve, benchmark, None if missing else risk_free),
                "expected": expected_risk(weights, held_prices, ASSET_CLASSES, equity_now),
                "trading": trading_activity(curve, store.fill_totals(portfolio_id), positions, config.initial_cash,
                                            store.income_totals(portfolio_id)),
                "limits": config.risk.__dict__}

    # ----- strategies, universe, backtests -----

    def code_error(exc: StrategyCodeError):
        raise HTTPException(422, {"message": exc.detail, "line": exc.line, "logs": exc.logs})

    def using_code(name: str, portfolios: list) -> List[str]:
        """Portfolios trading any version of the code strategy `name`."""
        return [p["portfolio_id"] for p in portfolios if p["strategy"].startswith(f"user:{name}@")]

    @app.get("/api/strategies")
    def strategies():
        portfolios = store.list_portfolios()
        built_in = [{**describe(s), "portfolios": [p["portfolio_id"] for p in portfolios
                                                   if canonical_name(p["strategy"]) == name]}
                    for name, s in all_strategies().items()]
        coded = [{"name": s["name"], "title": s["name"], "strategy_code": f"user:{s['name']}", "kind": "code",
                  "summary": s["description"], "details": "", "archived": bool(s["archived"]),
                  "params": {"latest_version": s["latest_version"]}, "lookback_days": None,
                  "portfolios": using_code(s["name"], portfolios)} for s in store.list_code_strategies()]
        return built_in + coded

    @app.get("/api/risk")
    def risk_dashboard():
        """Limit usage, risk measures, scenarios and events of every portfolio."""
        return risk_overview(store)

    @app.get("/api/strategies/{name}/code")
    def strategy_code(name: str, params: str = "{}"):
        """A built-in strategy's logic as editor code, with the given settings (JSON)."""
        if canonical_name(name) not in BUILT_IN:
            raise HTTPException(404, f"{name!r} is not a built-in strategy")
        try:
            settings_used = json.loads(params)
            strategy = get_strategy(name, params=settings_used if isinstance(settings_used, dict) else None)
        except (ValueError, TypeError) as exc:
            invalid(exc)
        return {"name": strategy.name, "params": strategy.params, "code": strategy.editor_code()}

    @app.get("/api/presets")
    def presets():
        return store.list_presets()

    @app.put("/api/presets/{name}", dependencies=[Depends(require_token)])
    def save_preset(name: str, body: PresetBody):
        if not STRATEGY_NAME.match(name):
            invalid(ValueError("Name: 2-63 characters, lower-case letters, digits, '_' or '-'"))
        if body.strategy not in BUILT_IN:
            invalid(ValueError(f"Saved configurations are for built-in strategies: {sorted(BUILT_IN)}"))
        try:
            settings_used = get_strategy(body.strategy, params=body.params).params  # checked, defaults filled in
        except ValueError as exc:
            invalid(exc)
        return store.save_preset(name, body.strategy, settings_used, body.description)

    @app.delete("/api/presets/{name}", status_code=204, dependencies=[Depends(require_token)])
    def delete_preset(name: str):
        if not store.delete_preset(name):
            raise HTTPException(404, f"No saved configuration {name!r}")

    # ----- trade planner and journal -----

    def checked_plan(body: TradePlanBody, today: date) -> Plan:
        try:
            return plan_trade(body.request(), store.trade_rules(), store.trades(), today)
        except ValueError as exc:
            invalid(exc)

    def plan_json(plan: Plan) -> dict:
        return {**asdict(plan), "rules": store.trade_rules().to_dict()}

    @app.get("/api/trade-rules")
    def get_trade_rules():
        return store.trade_rules().to_dict()

    @app.put("/api/trade-rules", dependencies=[Depends(require_token)])
    def put_trade_rules(body: TradeRulesBody):
        try:
            return store.save_trade_rules(updated(store.trade_rules(), body)).to_dict()
        except ValueError as exc:
            invalid(exc)

    @app.post("/api/trades/plan")
    def plan_a_trade(body: TradePlanBody):
        return plan_json(checked_plan(body, date.today()))

    @app.get("/api/trades")
    def trade_journal():
        journal = store.trades()
        return {"trades": journal, "stats": journal_stats(journal), "rules": store.trade_rules().to_dict()}

    @app.post("/api/trades", status_code=201, dependencies=[Depends(require_token)])
    def record_trade(body: TradeBody):
        opened_on = body.opened_on or date.today()
        plan = checked_plan(body, opened_on)  # checked again here: the record keeps what the rules said
        req = body.request()
        return store.add_trade(dict(
            opened_on=opened_on.isoformat(), symbol=req.symbol, direction=req.direction, entry=req.entry,
            stop=req.stop, target=req.target, leverage=req.leverage, units=plan.units,
            risk_amount=plan.risk_amount, position_value=plan.position_value, verdict=plan.verdict,
            checks=[asdict(c) for c in plan.checks], reason=body.reason.strip()))

    @app.post("/api/trades/{trade_id}/close", dependencies=[Depends(require_token)])
    def close_trade(trade_id: int, body: TradeCloseBody):
        trade = store.trade(trade_id)
        if trade is None:
            raise HTTPException(404, f"No trade {trade_id}")
        if trade["closed_on"] is not None:
            raise HTTPException(409, f"Trade {trade_id} is already closed")
        closed_on = (body.closed_on or date.today()).isoformat()
        if closed_on < trade["opened_on"]:
            invalid(ValueError("a trade cannot close before it opened"))
        pnl = trade_pnl(trade["direction"], trade["entry"], body.exit_price, trade["units"], body.fees)
        return store.close_trade(trade_id, closed_on, body.exit_price, body.fees, pnl, body.notes)

    @app.delete("/api/trades/{trade_id}", status_code=204, dependencies=[Depends(require_token)])
    def delete_trade(trade_id: int):
        if not store.delete_trade(trade_id):
            raise HTTPException(404, f"No trade {trade_id}")

    # ----- valuation agent -----

    @app.get("/api/valuation")
    def valuation_list():
        rows = store.latest_assessments()
        names = {t: i.name for t, i in BY_TICKER.items()}
        first = rows[0] if rows else {}
        return {"as_of": first.get("as_of"), "model_version": first.get("model_version"),
                "stocks": [{k: r[k] for k in ("ticker", "sector", "verdict", "value_score", "confidence", "price")}
                           | {"name": names.get(r["ticker"], r["ticker"]),
                              "group": BY_TICKER[r["ticker"]].group if r["ticker"] in BY_TICKER else "",
                              "metrics": {k: r["metrics"].get(k) for k in VALUATION_SUMMARY},
                              "top_reason": r["reasons"][0]["text"] if r["reasons"] else None}
                           for r in rows]}

    @app.get("/api/valuation/backtest")
    def valuation_backtest_report():
        path = BACKTEST_REPORT
        if not os.path.exists(path):
            raise HTTPException(404, "No historical test yet; run `python -m src.service valuation-backtest`")
        with open(path) as fh:
            report = json.load(fh)
        months = path.replace(".report.json", ".months.csv")
        if os.path.exists(months):  # growth of $1 by month, for the chart
            m = pd.read_csv(months)
            report["growth"] = [{"date": e, **{k: float(v) for k, v in row.items()}}
                                for e, row in zip(m["exit"], (1 + m[["long_short", "long", "spy"]]).cumprod()
                                                  .to_dict("records"))]
        return report

    @app.get("/api/baskets")
    def basket_list():
        return [{k: b[k] for k in ("id", "name", "formed_on", "model_version", "size", "created_at")}
                for b in store.list_baskets()]

    @app.get("/api/baskets/{basket_id}")
    def basket_detail(basket_id: int):
        basket = store.basket(basket_id)
        if basket is None:
            raise HTTPException(404, f"No basket {basket_id}")
        start, end = basket_window(basket, last_finished_session(datetime.now(timezone.utc)))
        try:
            history = load_history(store, market_data, basket_tickers(basket), start, end, warmup=1)
            adjusted = history.adjusted
        except (BacktestError, ValueError) as exc:
            if end > start:
                raise HTTPException(503, f"Prices unavailable: {exc}")
            adjusted = pd.DataFrame()
        return {**basket, **basket_performance(basket, adjusted)}

    @app.get("/api/valuation/{ticker}")
    def valuation_detail(ticker: str):
        found = next((r for r in store.latest_assessments() if r["ticker"] == ticker.upper()), None)
        if found is None:
            raise HTTPException(404, f"No valuation for {ticker}; run `python -m src.service valuation`")
        return {**found, "name": BY_TICKER[found["ticker"]].name if found["ticker"] in BY_TICKER else found["ticker"],
                "history": store.assessment_history(found["ticker"])}

    @app.get("/api/code-strategies")
    def code_strategies():
        portfolios = store.list_portfolios()
        return [{**s, "reference": reference(s["name"], s["latest_version"]),
                 "portfolios": using_code(s["name"], portfolios)} for s in store.list_code_strategies()]

    @app.get("/api/code-strategies/library")
    def code_library():
        return {"functions": describe_library(), "templates": TEMPLATES}

    @app.get("/api/code-strategies/{name}")
    def code_strategy(name: str, version: Optional[int] = None):
        found = store.code_strategy(name, version)
        if found is None:
            raise HTTPException(404, f"No saved strategy {name!r}" + (f" version {version}" if version else ""))
        return {**found, "reference": reference(name, found["version"]),
                "versions": store.code_strategy_versions(name)}

    @app.post("/api/code-strategies", status_code=201, dependencies=[Depends(require_token)])
    def save_code_strategy(body: SaveCodeBody):
        if not STRATEGY_NAME.match(body.name):
            invalid(ValueError("Name: 2-63 characters, lower-case letters, digits, '_' or '-'"))
        if body.name in all_strategies():
            invalid(ValueError(f"{body.name!r} is a built-in strategy name"))
        # Only code that runs on today's prices can be saved, so a saved
        # strategy cannot fail later inside a portfolio for a simple bug.
        response = dry_run(body.code, body.tickers, days=1)
        version = store.save_code_strategy(body.name, body.description, body.code, response["lookback"], body.note)
        return code_strategy(body.name, version)

    @app.put("/api/code-strategies/{name}/archived", dependencies=[Depends(require_token)])
    def archive_code_strategy(name: str, body: ArchiveBody):
        try:
            store.set_code_strategy_archived(name, body.archived)
        except KeyError:
            raise HTTPException(404, f"No saved strategy {name!r}") from None
        return code_strategy(name)

    @app.delete("/api/code-strategies/{name}", status_code=204, dependencies=[Depends(require_token)])
    def delete_code_strategy(name: str):
        users = using_code(name, store.list_portfolios())
        if users:
            raise HTTPException(409, f"{name} is traded by {', '.join(users)}: archive it instead, or delete "
                                     "those portfolios first")
        try:
            store.delete_code_strategy(name)
        except KeyError:
            raise HTTPException(404, f"No saved strategy {name!r}") from None

    def dry_run(code: str, tickers: List[str], days: int) -> dict:
        try:
            info = inspect_code(code, tickers)
            end = last_finished_session(datetime.now(timezone.utc))
            start = end - pd.Timedelta(days=days * 2 + 5).to_pytimedelta()
            history = load_history(store, market_data, tickers, start, end, info["lookback"] + days)
            wanted = [d.date().isoformat() for d in history.adjusted.index[-days:]]
            return run_sandbox(code, tickers, history.adjusted, wanted)
        except StrategyCodeError as exc:
            code_error(exc)
        except (ValueError, BacktestError) as exc:
            invalid(exc)

    @app.post("/api/code-strategies/check", dependencies=[Depends(require_token)])
    def check_code(body: CheckCodeBody):
        """Run the code on the latest prices for the last few days, without saving."""
        response = dry_run(body.code, body.tickers, body.days)
        return {"lookback": response["lookback"], "assets": response["assets"], "logs": response["logs"],
                "targets": response["targets"]}

    @app.get("/api/universe")
    def universe():
        return [{"ticker": i.ticker, "name": i.name, "asset_class": i.asset_class, "kind": i.kind,
                 "sector": i.sector} for i in INSTRUMENTS]

    @app.post("/api/backtests", status_code=201, dependencies=[Depends(require_token)])
    def create_backtest(body: BacktestBody):
        try:
            config = PortfolioConfig(strategy=body.strategy, initial_cash=body.initial_cash,
                                     fee_rate=body.fee_rate, slippage=body.slippage,
                                     tickers=tuple(body.tickers or settings.tickers), risk=body.risk.limits(),
                                     execution=body.execution, strategy_params=body.strategy_params)
            config = config.validate(store).pinned(store)  # saved with every setting written out
            result = run_backtest(config, body.start, body.end, store, market_data, risk_free=fred)
        except (ValueError, BacktestError) as exc:
            invalid(exc)
        backtest_id = store.save_backtest(body.name, config, body.start.isoformat(), body.end.isoformat(),
                                          result["summary"], result)
        return graded(store.get_backtest(backtest_id))

    def graded(backtest: dict) -> dict:
        backtest["summary"]["grade"] = grade(backtest["summary"])
        return backtest

    @app.get("/api/backtests")
    def list_backtests():
        return [graded(b) for b in store.list_backtests()]

    @app.get("/api/backtests/{backtest_id}")
    def get_backtest(backtest_id: int):
        found = store.get_backtest(backtest_id)
        if found is None:
            raise HTTPException(404, f"No backtest {backtest_id}")
        return graded(found)

    # ----- evaluations (run in the background; the app polls their progress) -----

    store.fail_interrupted_evaluations()

    def run_evaluation(evaluation_id: int, spec: EvaluationSpec, snapshot: Optional[str] = None):
        def progress(fraction: float, message: str):
            store.update_evaluation(evaluation_id, progress=round(fraction, 3), message=message)
        try:
            report = evaluate(spec, store, market_data, progress, risk_free=fred, snapshot=snapshot)
            store.update_evaluation(evaluation_id, status="completed", progress=1.0, message="done", report=report)
        except Exception as exc:  # reported in the evaluation, not lost in a thread
            log.exception("evaluation %s failed", evaluation_id)
            store.update_evaluation(evaluation_id, status="failed", message=f"{type(exc).__name__}: {exc}")

    @app.post("/api/evaluations", status_code=202, dependencies=[Depends(require_token)])
    def create_evaluation(body: EvaluationBody):
        try:
            spec = prepare(body.spec(settings), store)
        except ValueError as exc:
            invalid(exc)
        return start_evaluation(body.name, spec)

    starting = threading.Lock()

    def start_evaluation(name: str, spec: EvaluationSpec, snapshot: Optional[str] = None) -> dict:
        with starting:  # the check and the create together, so two requests cannot both pass
            if any(e["status"] == "running" for e in store.list_evaluations(limit=20)):
                raise HTTPException(409, "An evaluation is already running; wait for it to finish")
            evaluation_id = store.create_evaluation(name, spec.to_dict())
        threading.Thread(target=run_evaluation, args=(evaluation_id, spec, snapshot), daemon=True,
                         name=f"evaluation-{evaluation_id}").start()
        return store.get_evaluation(evaluation_id)

    @app.get("/api/evaluations")
    def list_evaluations():
        return store.list_evaluations()

    def evaluation_or_404(evaluation_id: int) -> dict:
        found = store.get_evaluation(evaluation_id)
        if found is None:
            raise HTTPException(404, f"No evaluation {evaluation_id}")
        return found

    @app.get("/api/evaluations/{evaluation_id}")
    def get_evaluation(evaluation_id: int):
        return evaluation_or_404(evaluation_id)

    @app.post("/api/evaluations/{evaluation_id}/rerun", status_code=202, dependencies=[Depends(require_token)])
    def rerun_evaluation(evaluation_id: int):
        """The same request on the same data snapshot, with the current code."""
        found = evaluation_or_404(evaluation_id)
        snapshot = ((found["report"] or {}).get("provenance") or {}).get("snapshot")
        if not snapshot:
            raise HTTPException(409, f"Evaluation {evaluation_id} has no data snapshot to rerun on")
        return start_evaluation(f"{found['name']} (rerun of #{evaluation_id})"[:128],
                                EvaluationSpec.from_dict(found["spec"]), snapshot)

    @app.get("/api/evaluations/{evaluation_id}/report.md", response_class=PlainTextResponse)
    def evaluation_markdown(evaluation_id: int):
        found = evaluation_or_404(evaluation_id)
        if found["report"] is None:
            raise HTTPException(409, f"Evaluation {evaluation_id} is {found['status']}")
        return PlainTextResponse(report_markdown(found["report"], found["name"]), headers={
            "Content-Disposition": f'attachment; filename="evaluation-{evaluation_id}.md"'})

    # ----- market and alternative data -----

    cache = TTLCache()
    hub = QuoteHub(live) if live else None

    def need_live():
        if live is None:
            raise HTTPException(503, "No live market data source is configured")
        return live

    def safely(fetch):
        try:
            return fetch()
        except HTTPException:
            raise
        except Exception as exc:  # provider down or rate-limited: say so instead of a 500
            raise HTTPException(502, f"Market data provider failed: {type(exc).__name__}: {exc}")

    def snapshot_body():
        return {**hub.snapshot, "groups": GROUPS, "error": hub.error}

    @app.get("/api/market/snapshot")
    async def market_snapshot():
        need_live()
        if hub.snapshot is None:
            await asyncio.to_thread(safely, hub.refresh)
        hub.ensure_running()
        return snapshot_body()

    @app.get("/api/market/stream")
    async def market_stream(request: Request):
        need_live()
        hub.ensure_running()
        queue = hub.subscribe()

        async def events():
            try:
                if hub.snapshot is not None:
                    yield f"data: {json.dumps(snapshot_body())}\n\n"
                while not await request.is_disconnected():
                    try:
                        await asyncio.wait_for(queue.get(), timeout=15)
                        yield f"data: {json.dumps(snapshot_body())}\n\n"
                    except asyncio.TimeoutError:
                        yield ": keep-alive\n\n"
            finally:
                hub.unsubscribe(queue)

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.get("/api/market/intraday")
    def market_intraday():
        source = need_live()
        symbols = [s for s, _ in INDICES]
        paths = safely(lambda: cache.get("intraday", 120, lambda: source.intraday(symbols)))
        return {s: [{"time": t.isoformat(), "value": float(v)} for t, v in series.items()]
                for s, series in paths.items()}

    @app.get("/api/market/history/{symbol}")
    def market_history(symbol: str, range: str = "6mo"):
        source = need_live()
        symbol = symbol.upper()
        if not SYMBOL.match(symbol) or range not in RANGES:
            raise HTTPException(422, f"Unknown symbol or range; ranges: {sorted(RANGES)}")
        period, interval, shown = RANGES[range]
        ttl = 60 if interval != "1d" else 600
        bars = safely(lambda: cache.get(f"bars:{symbol}:{period}:{interval}", ttl,
                                        lambda: source.bars(symbol, period, interval)))
        if bars.empty:
            raise HTTPException(404, f"No prices for {symbol}")
        table = with_indicators(bars)
        # Indicators are computed on the longer history first, then only the range is shown.
        if shown == "ytd":
            table = table[table.index.year == table.index[-1].year]
        elif isinstance(shown, tuple):  # the last n trading days, by New York date
            local = table.index.tz_convert("America/New_York") if table.index.tz else table.index
            days = sorted(set(local.date))[-shown[1]:]
            table = table[pd.Index(local.date).isin(days)]
        elif shown:
            table = table.iloc[-shown:]
        daily = interval == "1d"
        rows = []
        for stamp, row in table.iterrows():
            point = {"time": stamp.date().isoformat() if daily else int(stamp.timestamp())}
            for column in table.columns:
                value = row.get(column)
                point[column] = None if value is None or pd.isna(value) else float(value)
            rows.append(point)
        return {"symbol": symbol, "name": NAMES.get(symbol, symbol), "range": range, "interval": interval, "bars": rows}

    @app.get("/api/market/performance")
    def market_performance(symbols: str = ""):
        """1D to 5Y and YTD returns (dividends included) for the given symbols, or the indices and sectors."""
        source = need_live()
        wanted = sorted({s.strip().upper() for s in symbols.split(",") if s.strip()}) or \
            [s for s, _ in INDICES] + [s for s, _ in SECTORS]
        if len(wanted) > 80 or not all(SYMBOL.match(s) for s in wanted):
            raise HTTPException(422, "Up to 80 valid symbols, separated by commas")
        history = safely(lambda: cache.get("performance:" + ",".join(wanted), 900,
                                           lambda: source.daily(wanted, "6y")))  # 5-year returns
        return period_returns(history)

    @app.get("/api/market/breadth")
    def market_breadth():
        source = need_live()
        history = safely(lambda: cache.get("breadth", 900, lambda: source.daily(STOCKS, "1y")))
        return breadth(history)

    @app.get("/api/alt/macro")
    def alt_macro():
        if fred is None:
            raise HTTPException(503, "No macro data source is configured")
        return cache.get("macro", 6 * 3600, lambda: macro_snapshot(fred, date.today()))

    @app.get("/api/alt/outlooks")
    def alt_outlooks():
        return outlook_snapshot()

    @app.get("/api/alt/news")
    def alt_news(symbol: str = "SPY"):
        source = need_live()
        symbol = symbol.upper()
        if not SYMBOL.match(symbol):
            raise HTTPException(422, "Unknown symbol")
        items = safely(lambda: cache.get(f"news:{symbol}", 600, lambda: source.headlines(symbol)))
        return [{**item, "tone": headline_tone(item["title"])} for item in items[:30]]

    # ----- research -----

    @app.get("/api/research")
    def research_index():
        return research_sets(research_root)

    @app.get("/api/research/training")
    def research_training():
        return training_runs(research_root)

    @app.get("/api/research/{dataset}/{cost}/{split}")
    def research_detail(dataset: str, cost: str, split: str):
        if not (NAME.match(dataset) and NAME.match(cost) and split in ("val", "test")):
            raise HTTPException(404, "Unknown result set")
        path = os.path.join(research_root, "docs", "results", f"{dataset}_{cost}_{split}.json")
        if not os.path.exists(path):
            raise HTTPException(404, "Results not produced yet")
        return {"summary": _read_json(path), "curves": research_curves(research_root, dataset, cost, split)}

    # ----- front end (single-page app) -----

    @app.get("/{path:path}", include_in_schema=False)
    def front_end(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Unknown API route")
        index = os.path.join(ui_dir, "index.html")
        if not os.path.exists(index):
            return HTMLResponse("<h1>Front end not built</h1><p>Run <code>npm ci && npm run build</code> "
                                "in <code>frontend/</code>. The API is at <a href='/docs'>/docs</a>.</p>")
        candidate = os.path.realpath(os.path.join(ui_dir, path))
        if path and candidate.startswith(os.path.realpath(ui_dir) + os.sep) and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(index)

    return app
