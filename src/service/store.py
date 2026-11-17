"""
The service's database: the durable record of every portfolio.

SQLAlchemy Core (no ORM) so the same code runs on a SQLite file locally
and on PostgreSQL in Docker or the cloud. Dates are ISO strings.

Tables
------
portfolios   one per strategy: starting cash, settings, kill-switch state
equity       end-of-day cash, equity, peak and drawdown. (portfolio, date)
             is the primary key, which is what makes a day idempotent: a
             day that is already recorded is never traded again.
positions    end-of-day shares, price and value per asset
targets      what the strategy asked for and what risk approved
risk_events  every risk rule that fired, and why
orders       every order sent to the broker
fills        every execution: price, commission, slippage
run_log      every attempt (completed, skipped, failed), for operations

A trading day is written in one transaction: all of it or none of it.
"""

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional

import sqlalchemy as sa

metadata = sa.MetaData()

portfolios = sa.Table(
    "portfolios", metadata,
    sa.Column("portfolio_id", sa.String(64), primary_key=True),
    sa.Column("strategy", sa.String(64), nullable=False),
    sa.Column("initial_cash", sa.Float, nullable=False),
    sa.Column("settings", sa.Text, nullable=False),
    sa.Column("created_at", sa.String(32), nullable=False),
    sa.Column("kill_switch", sa.Boolean, nullable=False, default=False),
    sa.Column("kill_reason", sa.Text),
    sa.Column("kill_updated_at", sa.String(32)),
)
equity = sa.Table(
    "equity", metadata,
    sa.Column("portfolio_id", sa.ForeignKey("portfolios.portfolio_id"), primary_key=True),
    sa.Column("date", sa.String(10), primary_key=True),
    sa.Column("cash", sa.Float, nullable=False),
    sa.Column("equity", sa.Float, nullable=False),
    sa.Column("peak_equity", sa.Float, nullable=False),
    sa.Column("drawdown", sa.Float, nullable=False),
    sa.Column("source", sa.String(16), nullable=False),  # "live" or "backfill"
)
positions = sa.Table(
    "positions", metadata,
    sa.Column("portfolio_id", sa.ForeignKey("portfolios.portfolio_id"), primary_key=True),
    sa.Column("date", sa.String(10), primary_key=True),
    sa.Column("symbol", sa.String(16), primary_key=True),
    sa.Column("quantity", sa.Float, nullable=False),
    sa.Column("price", sa.Float, nullable=False),
    sa.Column("value", sa.Float, nullable=False),
)
targets = sa.Table(
    "targets", metadata,
    sa.Column("portfolio_id", sa.ForeignKey("portfolios.portfolio_id"), primary_key=True),
    sa.Column("date", sa.String(10), primary_key=True),
    sa.Column("symbol", sa.String(16), primary_key=True),
    sa.Column("strategy_weight", sa.Float, nullable=False),
    sa.Column("approved_weight", sa.Float),  # NULL: risk froze trading that day
)
risk_events = sa.Table(
    "risk_events", metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("portfolio_id", sa.ForeignKey("portfolios.portfolio_id"), nullable=False),
    sa.Column("date", sa.String(10), nullable=False),
    sa.Column("rule", sa.String(32), nullable=False),
    sa.Column("detail", sa.Text, nullable=False),
)
orders = sa.Table(
    "orders", metadata,
    sa.Column("order_id", sa.String(128), primary_key=True),
    sa.Column("portfolio_id", sa.ForeignKey("portfolios.portfolio_id"), nullable=False),
    sa.Column("date", sa.String(10), nullable=False),
    sa.Column("symbol", sa.String(16), nullable=False),
    sa.Column("side", sa.String(4), nullable=False),
    sa.Column("quantity", sa.Float, nullable=False),
    sa.Column("order_type", sa.String(8), nullable=False),
    sa.Column("status", sa.String(16), nullable=False),
)
fills = sa.Table(
    "fills", metadata,
    sa.Column("order_id", sa.ForeignKey("orders.order_id"), primary_key=True),
    sa.Column("date", sa.String(10), nullable=False),
    sa.Column("symbol", sa.String(16), nullable=False),
    sa.Column("quantity", sa.Float, nullable=False),
    sa.Column("price", sa.Float, nullable=False),
    sa.Column("commission", sa.Float, nullable=False),
    sa.Column("slippage_cost", sa.Float, nullable=False),
)
run_log = sa.Table(
    "run_log", metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("portfolio_id", sa.String(64), nullable=False),
    sa.Column("date", sa.String(10)),
    sa.Column("status", sa.String(16), nullable=False),  # completed / skipped / failed
    sa.Column("message", sa.Text, nullable=False),
    sa.Column("logged_at", sa.String(32), nullable=False),
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class PortfolioState:
    date: Optional[str]          # None before the first trading day
    cash: float
    positions: Dict[str, float]  # shares per symbol
    equity: float
    peak_equity: float


@dataclass
class DayRecord:
    portfolio_id: str
    date: str
    source: str
    cash: float
    equity: float
    peak_equity: float
    positions: Dict[str, float]
    prices: Dict[str, float]
    strategy_weights: Dict[str, float]
    approved_weights: Optional[Dict[str, float]]
    risk_events: list
    orders: list
    fills: list
    engage_kill_switch: Optional[str] = None  # reason, if risk engaged it today


class Store:
    def __init__(self, url: str):
        if url.startswith("sqlite:///"):
            import os
            folder = os.path.dirname(url[len("sqlite:///"):])
            if folder:
                os.makedirs(folder, exist_ok=True)
        self.engine = sa.create_engine(url, future=True)
        metadata.create_all(self.engine)

    # ---------- portfolios ----------

    def ensure_portfolio(self, portfolio_id: str, strategy: str, initial_cash: float, settings: dict):
        """Create the portfolio, or check an existing one has the same settings.

        Changing the settings of a running portfolio would make its history
        mean something different, so it is refused: start a new portfolio.
        """
        encoded = json.dumps(settings, sort_keys=True)
        with self.engine.begin() as conn:
            row = conn.execute(sa.select(portfolios.c.settings)
                               .where(portfolios.c.portfolio_id == portfolio_id)).first()
            if row is None:
                conn.execute(portfolios.insert().values(
                    portfolio_id=portfolio_id, strategy=strategy, initial_cash=initial_cash,
                    settings=encoded, created_at=_now(), kill_switch=False))
            elif row.settings != encoded:
                raise ValueError(f"Portfolio {portfolio_id} exists with different settings; "
                                 "give the new configuration a new portfolio id.")

    def portfolio(self, portfolio_id: str):
        with self.engine.connect() as conn:
            return conn.execute(sa.select(portfolios)
                                .where(portfolios.c.portfolio_id == portfolio_id)).mappings().first()

    def list_portfolios(self) -> List[dict]:
        with self.engine.connect() as conn:
            return [dict(r) for r in conn.execute(sa.select(portfolios).order_by(portfolios.c.portfolio_id))
                    .mappings()]

    def set_kill_switch(self, portfolio_id: str, engaged: bool, reason: str, conn=None):
        statement = (portfolios.update().where(portfolios.c.portfolio_id == portfolio_id)
                     .values(kill_switch=engaged, kill_reason=reason, kill_updated_at=_now()))
        if conn is not None:
            conn.execute(statement)
            return
        with self.engine.begin() as own:
            if own.execute(statement).rowcount == 0:
                raise KeyError(portfolio_id)

    # ---------- state ----------

    def has_day(self, portfolio_id: str, day: str) -> bool:
        with self.engine.connect() as conn:
            return conn.execute(sa.select(equity.c.date).where(
                (equity.c.portfolio_id == portfolio_id) & (equity.c.date == day))).first() is not None

    def state(self, portfolio_id: str) -> PortfolioState:
        """Cash, shares and peak after the latest recorded day."""
        with self.engine.connect() as conn:
            last = conn.execute(sa.select(equity).where(equity.c.portfolio_id == portfolio_id)
                                .order_by(equity.c.date.desc()).limit(1)).mappings().first()
            if last is None:
                cash = conn.execute(sa.select(portfolios.c.initial_cash)
                                    .where(portfolios.c.portfolio_id == portfolio_id)).scalar_one()
                return PortfolioState(None, cash, {}, cash, cash)
            rows = conn.execute(sa.select(positions.c.symbol, positions.c.quantity).where(
                (positions.c.portfolio_id == portfolio_id) & (positions.c.date == last["date"])))
            held = {r.symbol: r.quantity for r in rows if r.quantity != 0}
        return PortfolioState(last["date"], last["cash"], held, last["equity"], last["peak_equity"])

    def record_day(self, rec: DayRecord):
        with self.engine.begin() as conn:
            drawdown = 1.0 - rec.equity / rec.peak_equity
            conn.execute(equity.insert().values(
                portfolio_id=rec.portfolio_id, date=rec.date, cash=rec.cash, equity=rec.equity,
                peak_equity=rec.peak_equity, drawdown=drawdown, source=rec.source))
            for symbol, qty in rec.positions.items():
                if qty != 0:
                    price = rec.prices[symbol]
                    conn.execute(positions.insert().values(
                        portfolio_id=rec.portfolio_id, date=rec.date, symbol=symbol,
                        quantity=qty, price=price, value=qty * price))
            for symbol, weight in rec.strategy_weights.items():
                approved = None if rec.approved_weights is None else rec.approved_weights.get(symbol, 0.0)
                conn.execute(targets.insert().values(
                    portfolio_id=rec.portfolio_id, date=rec.date, symbol=symbol,
                    strategy_weight=weight, approved_weight=approved))
            for event in rec.risk_events:
                conn.execute(risk_events.insert().values(
                    portfolio_id=rec.portfolio_id, date=rec.date, rule=event.rule, detail=event.detail))
            for order in rec.orders:
                conn.execute(orders.insert().values(
                    order_id=order.order_id, portfolio_id=rec.portfolio_id, date=order.date,
                    symbol=order.symbol, side=order.side.value, quantity=order.quantity,
                    order_type=order.order_type, status="filled"))
            for fill in rec.fills:
                conn.execute(fills.insert().values(
                    order_id=fill.order_id, date=fill.date, symbol=fill.symbol,
                    quantity=fill.signed_quantity, price=fill.price, commission=fill.commission,
                    slippage_cost=fill.slippage_cost))
            if rec.engage_kill_switch:
                self.set_kill_switch(rec.portfolio_id, True, rec.engage_kill_switch, conn=conn)
            conn.execute(run_log.insert().values(
                portfolio_id=rec.portfolio_id, date=rec.date, status="completed",
                message=f"{rec.source}: {len(rec.orders)} orders, equity {rec.equity:,.2f}", logged_at=_now()))

    def log_run(self, portfolio_id: str, day: Optional[str], status: str, message: str):
        with self.engine.begin() as conn:
            conn.execute(run_log.insert().values(portfolio_id=portfolio_id, date=day, status=status,
                                                 message=message[:2000], logged_at=_now()))

    # ---------- queries for the API ----------

    def _rows(self, statement) -> List[dict]:
        with self.engine.connect() as conn:
            return [dict(r) for r in conn.execute(statement).mappings()]

    def equity_curve(self, portfolio_id: str) -> List[dict]:
        return self._rows(sa.select(equity).where(equity.c.portfolio_id == portfolio_id).order_by(equity.c.date))

    def latest_positions(self, portfolio_id: str) -> List[dict]:
        last = sa.select(sa.func.max(equity.c.date)).where(equity.c.portfolio_id == portfolio_id).scalar_subquery()
        return self._rows(sa.select(positions).where(
            (positions.c.portfolio_id == portfolio_id) & (positions.c.date == last)).order_by(positions.c.symbol))

    def latest_targets(self, portfolio_id: str) -> List[dict]:
        last = sa.select(sa.func.max(targets.c.date)).where(targets.c.portfolio_id == portfolio_id).scalar_subquery()
        return self._rows(sa.select(targets).where(
            (targets.c.portfolio_id == portfolio_id) & (targets.c.date == last)).order_by(targets.c.symbol))

    def recent_orders(self, portfolio_id: str, limit: int = 50) -> List[dict]:
        joined = orders.join(fills, orders.c.order_id == fills.c.order_id, isouter=True)
        return self._rows(
            sa.select(orders, fills.c.price, fills.c.commission, fills.c.slippage_cost).select_from(joined)
            .where(orders.c.portfolio_id == portfolio_id)
            .order_by(orders.c.date.desc(), orders.c.order_id).limit(limit))

    def recent_risk_events(self, portfolio_id: str, limit: int = 50) -> List[dict]:
        return self._rows(sa.select(risk_events).where(risk_events.c.portfolio_id == portfolio_id)
                          .order_by(risk_events.c.id.desc()).limit(limit))

    def recent_runs(self, limit: int = 50) -> List[dict]:
        return self._rows(sa.select(run_log).order_by(run_log.c.id.desc()).limit(limit))

    def newest_day(self) -> Optional[str]:
        with self.engine.connect() as conn:
            return conn.execute(sa.select(sa.func.max(equity.c.date))).scalar()

    def ping(self) -> bool:
        with self.engine.connect() as conn:
            return conn.execute(sa.text("SELECT 1")).scalar() == 1
