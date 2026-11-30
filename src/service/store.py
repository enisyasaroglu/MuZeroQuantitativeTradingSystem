"""
The service's database: the durable record of every portfolio.

SQLAlchemy Core (no ORM) so the same code runs on a SQLite file locally
and on PostgreSQL in Docker or the cloud. Dates are ISO strings.

Tables
------
portfolios         id, configuration (strategy, money, costs, risk), active
                   flag and kill-switch state
portfolio_changes  audit log: every configuration change, with old and new value
equity             end-of-day cash, equity, peak and drawdown. (portfolio, date)
                   is the primary key, which makes a trading day idempotent
positions          end-of-day shares, price and value per asset
targets            what the strategy asked for and what risk approved
risk_events        every risk rule that fired, why, and for which asset
orders, fills      every order and its execution
run_log            every job attempt (completed, skipped, failed)
prices             cached daily prices (adjusted and raw close) per symbol
bars               cached raw open, high, low and volume per symbol and day
strategy_presets   saved settings for built-in strategies, by name
evaluations        strategy comparisons: request, status, progress and report
backtests          saved backtest requests and results
code_strategies    strategies written in the Strategy Builder
strategy_versions  every saved version of their code (portfolios pin a version)
alembic_version    schema revision (see schema.py and src/service/migrations)

A trading day is written in one transaction: all of it or none of it.
"""

import json
import os
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Dict, List, Optional, Sequence

import pandas as pd
import sqlalchemy as sa

from src.execution.orders import Order, Side
from src.service import schema
from src.service.config import PORTFOLIO_ID, AppSettings, PortfolioConfig, RiskLimits

metadata = sa.MetaData()

portfolios = sa.Table(
    "portfolios", metadata,
    sa.Column("portfolio_id", sa.String(64), primary_key=True),
    sa.Column("strategy", sa.String(64), nullable=False),
    sa.Column("initial_cash", sa.Float, nullable=False),
    sa.Column("config", sa.Text, nullable=False),
    sa.Column("active", sa.Boolean, nullable=False, default=True),
    sa.Column("created_at", sa.String(32), nullable=False),
    sa.Column("kill_switch", sa.Boolean, nullable=False, default=False),
    sa.Column("kill_reason", sa.Text),
    sa.Column("kill_updated_at", sa.String(32)),
)
portfolio_changes = sa.Table(
    "portfolio_changes", metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("portfolio_id", sa.ForeignKey("portfolios.portfolio_id"), nullable=False),
    sa.Column("changed_at", sa.String(32), nullable=False),
    sa.Column("field", sa.String(64), nullable=False),
    sa.Column("old_value", sa.Text),
    sa.Column("new_value", sa.Text),
    sa.Column("reason", sa.Text, nullable=False),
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
    sa.Column("symbol", sa.String(16)),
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
prices = sa.Table(
    "prices", metadata,
    sa.Column("symbol", sa.String(16), primary_key=True),
    sa.Column("date", sa.String(10), primary_key=True),
    sa.Column("adj_close", sa.Float, nullable=False),
    sa.Column("close", sa.Float, nullable=False),
    # Cash dividend per share going ex on this date (0 if none). NULL: not
    # known (cached before dividends were recorded), so the day is downloaded again.
    sa.Column("dividend", sa.Float, nullable=True),
)
income = sa.Table(  # dividends and interest on cash credited to a portfolio
    "income", metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("portfolio_id", sa.ForeignKey("portfolios.portfolio_id"), nullable=False, index=True),
    sa.Column("date", sa.String(10), nullable=False),
    sa.Column("kind", sa.String(16), nullable=False),  # dividend / interest
    sa.Column("symbol", sa.String(16)),               # the paying asset; NULL for interest
    sa.Column("amount", sa.Float, nullable=False),
)
bars = sa.Table(
    "bars", metadata,
    sa.Column("symbol", sa.String(16), primary_key=True),
    sa.Column("date", sa.String(10), primary_key=True),
    sa.Column("open", sa.Float, nullable=False),
    sa.Column("high", sa.Float, nullable=False),
    sa.Column("low", sa.Float, nullable=False),
    sa.Column("volume", sa.Float, nullable=False),
)
app_settings = sa.Table(  # one row: the Settings page (config.AppSettings), as JSON
    "app_settings", metadata,
    sa.Column("key", sa.String(32), primary_key=True),
    sa.Column("value", sa.Text, nullable=False),
    sa.Column("updated_at", sa.String(32), nullable=False),
)
alerts = sa.Table(  # every alert sent (alerts.py), with what each channel answered
    "alerts", metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("sent_at", sa.String(32), nullable=False),
    sa.Column("level", sa.String(16), nullable=False),
    sa.Column("key", sa.String(128), index=True),
    sa.Column("subject", sa.String(200), nullable=False),
    sa.Column("message", sa.Text, nullable=False),
    sa.Column("delivered", sa.Text, nullable=False),  # JSON {channel: "sent" or the error}
)
strategy_presets = sa.Table(
    "strategy_presets", metadata,
    sa.Column("name", sa.String(64), primary_key=True),
    sa.Column("strategy", sa.String(64), nullable=False),
    sa.Column("params", sa.Text, nullable=False),  # JSON
    sa.Column("description", sa.Text, nullable=False),
    sa.Column("updated_at", sa.String(32), nullable=False),
)
backtests = sa.Table(
    "backtests", metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("created_at", sa.String(32), nullable=False),
    sa.Column("name", sa.String(128), nullable=False),
    sa.Column("config", sa.Text, nullable=False),
    sa.Column("start", sa.String(10), nullable=False),
    sa.Column("end", sa.String(10), nullable=False),
    sa.Column("summary", sa.Text, nullable=False),
    sa.Column("result", sa.Text, nullable=False),
)
evaluations = sa.Table(
    "evaluations", metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("created_at", sa.String(32), nullable=False),
    sa.Column("name", sa.String(128), nullable=False),
    sa.Column("spec", sa.Text, nullable=False),               # JSON request
    sa.Column("status", sa.String(16), nullable=False),       # running / completed / failed
    sa.Column("progress", sa.Float, nullable=False),
    sa.Column("message", sa.Text, nullable=False),
    sa.Column("report", sa.Text),                             # JSON, when completed
)
code_strategies = sa.Table(
    "code_strategies", metadata,
    sa.Column("name", sa.String(64), primary_key=True),
    sa.Column("description", sa.Text, nullable=False),
    sa.Column("created_at", sa.String(32), nullable=False),
    sa.Column("latest_version", sa.Integer, nullable=False),
)
strategy_versions = sa.Table(
    "strategy_versions", metadata,
    sa.Column("name", sa.ForeignKey("code_strategies.name"), primary_key=True),
    sa.Column("version", sa.Integer, primary_key=True),
    sa.Column("code", sa.Text, nullable=False),
    sa.Column("lookback", sa.Integer, nullable=False),
    sa.Column("saved_at", sa.String(32), nullable=False),
    sa.Column("note", sa.Text, nullable=False),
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
    order_status: str = "filled"  # of today's new orders: "filled" (same close) or "pending" (next close)
    settled: Dict[str, str] = field(default_factory=dict)  # earlier pending orders -> filled/partial/cancelled
    income: list = field(default_factory=list)  # (kind, symbol or None, amount) credited today


class SchemaMismatch(RuntimeError):
    pass


class Store:
    def __init__(self, url: str):
        if url.startswith("sqlite:///"):
            folder = os.path.dirname(url[len("sqlite:///"):])
            if folder:
                os.makedirs(folder, exist_ok=True)
        if url == "sqlite://":
            # In memory (backtests): one shared connection, or each would see an empty database.
            self.engine = sa.create_engine(url, poolclass=sa.pool.StaticPool,
                                           connect_args={"check_same_thread": False})
        else:
            self.engine = sa.create_engine(url, future=True)
        self._check_schema()

    def _check_schema(self):
        """Create an empty database at the latest revision; refuse one that is behind.

        Only `python -m src.service migrate` changes an existing database's
        schema, after backing it up, so starting the server never alters it.
        """
        if not sa.inspect(self.engine).get_table_names():
            with self.engine.begin() as conn:
                metadata.create_all(conn)
                schema.stamp_head(conn)
            return
        if schema.current(self.engine) != schema.head():
            raise SchemaMismatch(f"The database is at {schema.describe(self.engine)}; this code needs revision "
                                 f"{schema.head()}. Run `python -m src.service migrate` (it backs the database "
                                 "up first).")

    # ---------- portfolios ----------

    def create_portfolio(self, portfolio_id: str, config: PortfolioConfig, reason: str = "created"):
        if not PORTFOLIO_ID.match(portfolio_id):
            raise ValueError("Portfolio id: 2-63 characters, lower-case letters, digits, '_' or '-'")
        config = config.validate(self).pinned(self)
        with self.engine.begin() as conn:
            if conn.execute(sa.select(portfolios.c.portfolio_id)
                            .where(portfolios.c.portfolio_id == portfolio_id)).first():
                raise ValueError(f"Portfolio {portfolio_id!r} already exists")
            conn.execute(portfolios.insert().values(
                portfolio_id=portfolio_id, strategy=config.strategy, initial_cash=config.initial_cash,
                config=json.dumps(config.to_dict(), sort_keys=True), active=True, created_at=_now(),
                kill_switch=False))
            conn.execute(portfolio_changes.insert().values(
                portfolio_id=portfolio_id, changed_at=_now(), field="portfolio", old_value=None,
                new_value=json.dumps(config.to_dict(), sort_keys=True), reason=reason))

    def ensure_defaults(self, defaults: Dict[str, PortfolioConfig]):
        """Create the default portfolios that do not exist yet. Existing ones are
        never changed from the environment: their configuration lives here."""
        existing = {p["portfolio_id"] for p in self.list_portfolios()}
        for portfolio_id, config in defaults.items():
            if portfolio_id not in existing:
                self.create_portfolio(portfolio_id, config, reason="default portfolio")

    def portfolio(self, portfolio_id: str):
        with self.engine.connect() as conn:
            row = conn.execute(sa.select(portfolios)
                               .where(portfolios.c.portfolio_id == portfolio_id)).mappings().first()
        return None if row is None else dict(row)

    def portfolio_config(self, portfolio_id: str) -> PortfolioConfig:
        row = self.portfolio(portfolio_id)
        if row is None:
            raise KeyError(portfolio_id)
        return PortfolioConfig.from_dict(json.loads(row["config"]))

    def list_portfolios(self, active_only: bool = False) -> List[dict]:
        statement = sa.select(portfolios).order_by(portfolios.c.portfolio_id)
        if active_only:
            statement = statement.where(portfolios.c.active.is_(True))
        return self._rows(statement)

    def update_risk(self, portfolio_id: str, risk: RiskLimits, reason: str):
        """Replace a portfolio's risk limits, recording each changed field."""
        risk.validate()
        old = self.portfolio_config(portfolio_id)
        new = replace(old, risk=risk)
        before, after = old.to_dict()["risk"], new.to_dict()["risk"]
        with self.engine.begin() as conn:
            conn.execute(portfolios.update().where(portfolios.c.portfolio_id == portfolio_id)
                         .values(config=json.dumps(new.to_dict(), sort_keys=True)))
            for key in after:
                if before.get(key) != after[key]:
                    conn.execute(portfolio_changes.insert().values(
                        portfolio_id=portfolio_id, changed_at=_now(), field=f"risk.{key}",
                        old_value=json.dumps(before.get(key)), new_value=json.dumps(after[key]), reason=reason))

    def set_active(self, portfolio_id: str, active: bool, reason: str):
        self._set_flag(portfolio_id, {"active": active}, "active", active, reason)

    def set_kill_switch(self, portfolio_id: str, engaged: bool, reason: str, conn=None):
        values = {"kill_switch": engaged, "kill_reason": reason, "kill_updated_at": _now()}
        self._set_flag(portfolio_id, values, "kill_switch", engaged, reason, conn)

    def _set_flag(self, portfolio_id, values, name, value, reason, conn=None):
        def apply(c):
            if c.execute(portfolios.update().where(portfolios.c.portfolio_id == portfolio_id)
                         .values(**values)).rowcount == 0:
                raise KeyError(portfolio_id)
            c.execute(portfolio_changes.insert().values(
                portfolio_id=portfolio_id, changed_at=_now(), field=name, old_value=None,
                new_value=json.dumps(value), reason=reason))
        if conn is not None:
            apply(conn)
        else:
            with self.engine.begin() as own:
                apply(own)

    def changes(self, portfolio_id: str, limit: int = 100) -> List[dict]:
        return self._rows(sa.select(portfolio_changes).where(portfolio_changes.c.portfolio_id == portfolio_id)
                          .order_by(portfolio_changes.c.id.desc()).limit(limit))

    # ---------- trading state ----------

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

    def holding_since(self, portfolio_id: str, symbol: str) -> Optional[str]:
        """First day of the current, unbroken run of days holding `symbol`."""
        with self.engine.connect() as conn:
            days = [r.date for r in conn.execute(
                sa.select(equity.c.date).where(equity.c.portfolio_id == portfolio_id)
                .order_by(equity.c.date.desc()))]
            held = {r.date for r in conn.execute(sa.select(positions.c.date).where(
                (positions.c.portfolio_id == portfolio_id) & (positions.c.symbol == symbol)
                & (positions.c.quantity > 0)))}
        since = None
        for day in days:
            if day not in held:
                break
            since = day
        return since

    def stops_since(self, portfolio_id: str, day: str) -> Dict[str, str]:
        """{symbol: date} of stop-losses triggered on or after `day`."""
        rows = self._rows(sa.select(risk_events.c.symbol, risk_events.c.date).where(
            (risk_events.c.portfolio_id == portfolio_id) & (risk_events.c.rule == "stop_loss")
            & (risk_events.c.date >= day)))
        return {r["symbol"]: r["date"] for r in rows if r["symbol"]}

    def record_day(self, rec: DayRecord):
        with self.engine.begin() as conn:
            drawdown = 1.0 - rec.equity / rec.peak_equity
            conn.execute(equity.insert().values(
                portfolio_id=rec.portfolio_id, date=rec.date, cash=rec.cash, equity=rec.equity,
                peak_equity=rec.peak_equity, drawdown=drawdown, source=rec.source))
            # One multi-row statement per table (executemany): a backtest writes thousands of days.
            def insert(table, rows):
                if rows:
                    conn.execute(table.insert(), rows)

            pid, day = rec.portfolio_id, rec.date
            insert(positions, [dict(portfolio_id=pid, date=day, symbol=s, quantity=q, price=rec.prices[s],
                                    value=q * rec.prices[s]) for s, q in rec.positions.items() if q != 0])
            insert(targets, [dict(portfolio_id=pid, date=day, symbol=s, strategy_weight=w,
                                  approved_weight=None if rec.approved_weights is None
                                  else rec.approved_weights.get(s, 0.0))
                             for s, w in rec.strategy_weights.items()])
            insert(risk_events, [dict(portfolio_id=pid, date=day, rule=e.rule, symbol=e.symbol, detail=e.detail)
                                 for e in rec.risk_events])
            insert(orders, [dict(order_id=o.order_id, portfolio_id=pid, date=o.date, symbol=o.symbol,
                                 side=o.side.value, quantity=o.quantity, order_type=o.order_type,
                                 status=rec.order_status) for o in rec.orders])
            for order_id, status in rec.settled.items():
                conn.execute(orders.update().where(orders.c.order_id == order_id).values(status=status))
            insert(fills, [dict(order_id=f.order_id, date=f.date, symbol=f.symbol, quantity=f.signed_quantity,
                                price=f.price, commission=f.commission, slippage_cost=f.slippage_cost)
                           for f in rec.fills])
            insert(income, [dict(portfolio_id=pid, date=day, kind=kind, symbol=symbol, amount=amount)
                            for kind, symbol, amount in rec.income])
            if rec.engage_kill_switch:
                self.set_kill_switch(rec.portfolio_id, True, rec.engage_kill_switch, conn=conn)
            conn.execute(run_log.insert().values(
                portfolio_id=rec.portfolio_id, date=rec.date, status="completed",
                message=f"{rec.source}: {len(rec.orders)} orders, equity {rec.equity:,.2f}", logged_at=_now()))

    def log_run(self, portfolio_id: str, day: Optional[str], status: str, message: str):
        with self.engine.begin() as conn:
            conn.execute(run_log.insert().values(portfolio_id=portfolio_id, date=day, status=status,
                                                 message=message[:2000], logged_at=_now()))

    # ---------- prices ----------

    def save_prices(self, adjusted: pd.DataFrame, close: pd.DataFrame,
                    day_bars: Optional[Dict[str, pd.DataFrame]] = None,
                    dividends: Optional[pd.DataFrame] = None):
        """Store complete daily prices, replacing what is there for those days
        (Yahoo revises adjusted prices when dividends are paid). `day_bars`
        (raw open, high, low, volume) are stored where all four are known.
        `dividends`: cash per share on each ex-date; without it none are assumed."""
        if adjusted.empty:
            return
        symbols = list(adjusted.columns)
        days = [d.date().isoformat() for d in adjusted.index]
        paid = (dividends.reindex(index=adjusted.index, columns=symbols).fillna(0.0) if dividends is not None
                else pd.DataFrame(0.0, index=adjusted.index, columns=symbols))
        rows = [{"symbol": symbol, "date": day, "adj_close": float(adjusted.at[stamp, symbol]),
                 "close": float(close.at[stamp, symbol]), "dividend": float(paid.at[stamp, symbol])}
                for stamp, day in zip(adjusted.index, days) for symbol in symbols]
        bar_rows = []
        if day_bars is not None:
            frames = {k: v.reindex(index=adjusted.index, columns=symbols) for k, v in day_bars.items()}
            for stamp, day in zip(adjusted.index, days):
                for symbol in symbols:
                    values = {k: frames[k].at[stamp, symbol] for k in ("open", "high", "low", "volume")}
                    if all(pd.notna(v) for v in values.values()):
                        bar_rows.append({"symbol": symbol, "date": day, **{k: float(v) for k, v in values.items()}})
        with self.engine.begin() as conn:
            conn.execute(prices.delete().where(prices.c.symbol.in_(symbols)
                                               & prices.c.date.between(min(days), max(days))))
            conn.execute(prices.insert(), rows)
            if bar_rows:
                conn.execute(bars.delete().where(bars.c.symbol.in_(symbols)
                                                 & bars.c.date.between(min(days), max(days))))
                conn.execute(bars.insert(), bar_rows)

    def forget_prices(self, symbols: Sequence[str], before: str):
        """Remove cached prices and bars of `symbols` dated before `before` (a split
        has changed their basis); they are downloaded again when next needed."""
        if not symbols:
            return
        with self.engine.begin() as conn:
            conn.execute(prices.delete().where(prices.c.symbol.in_(list(symbols)) & (prices.c.date < before)))
            conn.execute(bars.delete().where(bars.c.symbol.in_(list(symbols)) & (bars.c.date < before)))

    def load_bars(self, tickers: Sequence[str], start: str, end: str) -> Dict[str, pd.DataFrame]:
        """Raw open, high, low and volume as wide frames (empty if none cached)."""
        rows = self._rows(sa.select(bars).where(bars.c.symbol.in_(list(tickers))
                                                & bars.c.date.between(start, end)))
        names = ("open", "high", "low", "volume")
        if not rows:
            return {k: pd.DataFrame(columns=list(tickers)) for k in names}
        frame = pd.DataFrame(rows)
        frame["date"] = pd.to_datetime(frame["date"])
        return {k: frame.pivot(index="date", columns="symbol", values=k).reindex(columns=list(tickers)).sort_index()
                for k in names}

    def load_prices(self, tickers: Sequence[str], start: str, end: str):
        """(adjusted, close) wide frames for the cached days, or empty frames."""
        rows = self._rows(sa.select(prices).where(prices.c.symbol.in_(list(tickers))
                                                  & prices.c.date.between(start, end)))
        if not rows:
            return pd.DataFrame(columns=list(tickers)), pd.DataFrame(columns=list(tickers))
        frame = pd.DataFrame(rows)
        frame["date"] = pd.to_datetime(frame["date"])
        adjusted = frame.pivot(index="date", columns="symbol", values="adj_close").reindex(columns=list(tickers))
        close = frame.pivot(index="date", columns="symbol", values="close").reindex(columns=list(tickers))
        return adjusted.sort_index(), close.sort_index()

    def load_dividends(self, tickers: Sequence[str], start: str, end: str) -> pd.DataFrame:
        """Cash dividend per share on each cached day; NaN where not known."""
        rows = self._rows(sa.select(prices.c.symbol, prices.c.date, prices.c.dividend)
                          .where(prices.c.symbol.in_(list(tickers)) & prices.c.date.between(start, end)))
        if not rows:
            return pd.DataFrame(columns=list(tickers))
        frame = pd.DataFrame(rows)
        frame["date"] = pd.to_datetime(frame["date"])
        wide = frame.pivot(index="date", columns="symbol", values="dividend")
        return wide.reindex(columns=list(tickers)).sort_index()

    def income_totals(self, portfolio_id: str) -> List[dict]:
        """Dividends per asset and interest (symbol NULL) credited over the portfolio's life."""
        return self._rows(sa.select(income.c.kind, income.c.symbol, sa.func.sum(income.c.amount).label("amount"))
                          .where(income.c.portfolio_id == portfolio_id)
                          .group_by(income.c.kind, income.c.symbol))

    def price_range(self):
        with self.engine.connect() as conn:
            return conn.execute(sa.select(sa.func.min(prices.c.date), sa.func.max(prices.c.date))).one()

    # ---------- strategy presets ----------

    def save_preset(self, name: str, strategy: str, params: dict, description: str) -> dict:
        """Create or replace a named configuration. Portfolios copy the settings
        when they are created, so changing a preset never changes a portfolio."""
        values = dict(strategy=strategy, params=json.dumps(params, sort_keys=True),
                      description=description, updated_at=_now())
        with self.engine.begin() as conn:
            exists = conn.execute(sa.select(strategy_presets.c.name)
                                  .where(strategy_presets.c.name == name)).first()
            if exists:
                conn.execute(strategy_presets.update().where(strategy_presets.c.name == name).values(**values))
            else:
                conn.execute(strategy_presets.insert().values(name=name, **values))
        return self.preset(name)

    def preset(self, name: str) -> Optional[dict]:
        rows = self._rows(sa.select(strategy_presets).where(strategy_presets.c.name == name))
        return {**rows[0], "params": json.loads(rows[0]["params"])} if rows else None

    def list_presets(self) -> List[dict]:
        rows = self._rows(sa.select(strategy_presets).order_by(strategy_presets.c.name))
        return [{**r, "params": json.loads(r["params"])} for r in rows]

    def delete_preset(self, name: str) -> bool:
        with self.engine.begin() as conn:
            return conn.execute(strategy_presets.delete().where(strategy_presets.c.name == name)).rowcount > 0

    # ---------- app settings ----------

    def app_settings(self) -> AppSettings:
        """The Settings page's values; defaults until they are first saved."""
        rows = self._rows(sa.select(app_settings).where(app_settings.c.key == "app"))
        return AppSettings.from_dict(json.loads(rows[0]["value"])) if rows else AppSettings()

    def save_app_settings(self, values: AppSettings) -> AppSettings:
        values.validate()
        record = dict(value=json.dumps(values.to_dict(), sort_keys=True), updated_at=_now())
        with self.engine.begin() as conn:
            if conn.execute(sa.select(app_settings.c.key).where(app_settings.c.key == "app")).first():
                conn.execute(app_settings.update().where(app_settings.c.key == "app").values(**record))
            else:
                conn.execute(app_settings.insert().values(key="app", **record))
        return self.app_settings()

    # ---------- alerts ----------

    def record_alert(self, level: str, key: Optional[str], subject: str, message: str, delivered: dict):
        with self.engine.begin() as conn:
            conn.execute(alerts.insert().values(sent_at=_now(), level=level, key=key, subject=subject[:200],
                                                message=message[:4000], delivered=json.dumps(delivered)))

    def alert_delivered(self, key: str) -> bool:
        """Whether an alert with this key already reached at least one channel."""
        rows = self._rows(sa.select(alerts.c.delivered).where(alerts.c.key == key))
        return any("sent" in json.loads(r["delivered"]).values() for r in rows)

    def recent_alerts(self, limit: int = 50) -> List[dict]:
        rows = self._rows(sa.select(alerts).order_by(alerts.c.id.desc()).limit(limit))
        return [{**r, "delivered": json.loads(r["delivered"])} for r in rows]

    # ---------- code strategies ----------

    def save_code_strategy(self, name: str, description: str, code: str, lookback: int, note: str) -> int:
        """Store a new version (or the first one); returns the version number.

        Saving identical code again returns the existing latest version."""
        with self.engine.begin() as conn:
            row = conn.execute(sa.select(code_strategies).where(code_strategies.c.name == name)).mappings().first()
            if row is None:
                version = 1
                conn.execute(code_strategies.insert().values(name=name, description=description,
                                                             created_at=_now(), latest_version=1))
            else:
                latest = conn.execute(sa.select(strategy_versions.c.code).where(
                    (strategy_versions.c.name == name) & (strategy_versions.c.version == row["latest_version"])
                )).scalar_one()
                if latest == code:
                    if description != row["description"]:
                        conn.execute(code_strategies.update().where(code_strategies.c.name == name)
                                     .values(description=description))
                    return row["latest_version"]
                version = row["latest_version"] + 1
                conn.execute(code_strategies.update().where(code_strategies.c.name == name)
                             .values(latest_version=version, description=description))
            conn.execute(strategy_versions.insert().values(name=name, version=version, code=code, lookback=lookback,
                                                           saved_at=_now(), note=note))
        return version

    def code_strategy(self, name: str, version: Optional[int] = None) -> Optional[dict]:
        """The strategy with the code of `version` (default: latest)."""
        head = self._rows(sa.select(code_strategies).where(code_strategies.c.name == name))
        if not head:
            return None
        version = version or head[0]["latest_version"]
        found = self._rows(sa.select(strategy_versions).where(
            (strategy_versions.c.name == name) & (strategy_versions.c.version == version)))
        return {**head[0], **found[0]} if found else None

    def code_strategy_versions(self, name: str) -> List[dict]:
        return self._rows(sa.select(strategy_versions.c.version, strategy_versions.c.saved_at,
                                    strategy_versions.c.note, strategy_versions.c.lookback)
                          .where(strategy_versions.c.name == name).order_by(strategy_versions.c.version.desc()))

    def list_code_strategies(self) -> List[dict]:
        return self._rows(sa.select(code_strategies).order_by(code_strategies.c.name))

    # ---------- backtests ----------

    def save_backtest(self, name: str, config: PortfolioConfig, start: str, end: str,
                      summary: dict, result: dict) -> int:
        with self.engine.begin() as conn:
            return conn.execute(backtests.insert().values(
                created_at=_now(), name=name, config=json.dumps(config.to_dict()), start=start, end=end,
                summary=json.dumps(summary), result=json.dumps(result))).inserted_primary_key[0]

    def list_backtests(self, limit: int = 50) -> List[dict]:
        rows = self._rows(sa.select(backtests.c.id, backtests.c.created_at, backtests.c.name,
                                    backtests.c.config, backtests.c.start, backtests.c.end, backtests.c.summary)
                          .order_by(backtests.c.id.desc()).limit(limit))
        for row in rows:
            row["config"], row["summary"] = json.loads(row["config"]), json.loads(row["summary"])
        return rows

    def get_backtest(self, backtest_id: int) -> Optional[dict]:
        rows = self._rows(sa.select(backtests).where(backtests.c.id == backtest_id))
        if not rows:
            return None
        row = rows[0]
        for key in ("config", "summary", "result"):
            row[key] = json.loads(row[key])
        return row

    # ---------- evaluations ----------

    def create_evaluation(self, name: str, spec: dict) -> int:
        with self.engine.begin() as conn:
            return conn.execute(evaluations.insert().values(
                created_at=_now(), name=name, spec=json.dumps(spec), status="running", progress=0.0,
                message="queued")).inserted_primary_key[0]

    def update_evaluation(self, evaluation_id: int, **values):
        if "report" in values and values["report"] is not None:
            values["report"] = json.dumps(values["report"])
        with self.engine.begin() as conn:
            conn.execute(evaluations.update().where(evaluations.c.id == evaluation_id).values(**values))

    def fail_interrupted_evaluations(self) -> int:
        """Mark evaluations left running by a stopped server as failed."""
        with self.engine.begin() as conn:
            return conn.execute(evaluations.update().where(evaluations.c.status == "running").values(
                status="failed", message="interrupted: the server stopped while it was running")).rowcount

    def list_evaluations(self, limit: int = 50) -> List[dict]:
        rows = self._rows(sa.select(*[c for c in evaluations.c if c.name != "report"])
                          .order_by(evaluations.c.id.desc()).limit(limit))
        for row in rows:
            row["spec"] = json.loads(row["spec"])
        return rows

    def get_evaluation(self, evaluation_id: int) -> Optional[dict]:
        rows = self._rows(sa.select(evaluations).where(evaluations.c.id == evaluation_id))
        if not rows:
            return None
        row = rows[0]
        row["spec"] = json.loads(row["spec"])
        row["report"] = json.loads(row["report"]) if row["report"] else None
        return row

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

    def pending_orders(self, portfolio_id: str) -> List[Order]:
        """Orders decided on an earlier day and not yet filled, sells first."""
        rows = self._rows(sa.select(orders).where((orders.c.portfolio_id == portfolio_id)
                                                  & (orders.c.status == "pending")).order_by(orders.c.order_id))
        found = [Order(r["order_id"], r["date"], r["symbol"], Side(r["side"]), r["quantity"], r["order_type"])
                 for r in rows]
        return sorted(found, key=lambda o: o.side != Side.SELL)

    def recent_orders(self, portfolio_id: str, limit: int = 50) -> List[dict]:
        joined = orders.join(fills, orders.c.order_id == fills.c.order_id, isouter=True)
        return self._rows(
            sa.select(orders, fills.c.price, fills.c.commission, fills.c.slippage_cost).select_from(joined)
            .where(orders.c.portfolio_id == portfolio_id)
            .order_by(orders.c.date.desc(), orders.c.order_id).limit(limit))

    def fill_totals(self, portfolio_id: str) -> List[dict]:
        """Per asset, over the portfolio's life: net cash paid (signed quantity x fill price;
        sells negative), value traded, commission and slippage."""
        joined = fills.join(orders, fills.c.order_id == orders.c.order_id)
        return self._rows(
            sa.select(fills.c.symbol,
                      sa.func.sum(fills.c.quantity * fills.c.price).label("net_paid"),
                      sa.func.sum(sa.func.abs(fills.c.quantity) * fills.c.price).label("traded"),
                      sa.func.sum(fills.c.commission).label("commission"),
                      sa.func.sum(fills.c.slippage_cost).label("slippage"))
            .select_from(joined).where(orders.c.portfolio_id == portfolio_id)
            .group_by(fills.c.symbol).order_by(fills.c.symbol))

    def recent_risk_events(self, portfolio_id: str, limit: int = 50) -> List[dict]:
        return self._rows(sa.select(risk_events).where(risk_events.c.portfolio_id == portfolio_id)
                          .order_by(risk_events.c.id.desc()).limit(limit))

    def recent_risk_events_all(self, limit: int = 100) -> List[dict]:
        """The latest risk events of every portfolio, newest first."""
        return self._rows(sa.select(risk_events).order_by(risk_events.c.date.desc(), risk_events.c.id.desc())
                          .limit(limit))

    def recent_runs(self, limit: int = 50) -> List[dict]:
        return self._rows(sa.select(run_log).order_by(run_log.c.id.desc()).limit(limit))

    def newest_day(self) -> Optional[str]:
        with self.engine.connect() as conn:
            return conn.execute(sa.select(sa.func.max(equity.c.date))).scalar()

    def ping(self) -> bool:
        with self.engine.connect() as conn:
            return conn.execute(sa.text("SELECT 1")).scalar() == 1
