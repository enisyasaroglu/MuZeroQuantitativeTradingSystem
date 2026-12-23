"""
Historical test: short crypto pumps while Bitcoin is in a downtrend.

Pre-registered in docs/evaluations/short_crypto_pumps.md. At each daily close
(00:00 UTC), coins whose 3-day return is at least +30% are shorted at the next
day's open, if Bitcoin closed below its 200-day average. A short is bought back
at 16% above entry (or at the open if a later day opens above that), otherwise
at the close of its 10th day (the entry day counts as day 1). Each trade uses
10% of the account, at most 10 at a time: no leverage. Costs: 0.05% fee plus
0.05% slippage on each side, and the real funding paid or received.

The control shorts every coin in the universe, equally weighted, on the days the
same filter is on, so the test can tell the pumps' effect from simply being
short while crypto fell.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from src.service.valuation_backtest import stats

EXCLUDED = {"BTCUSDT", "ETHUSDT", "BTCDOMUSDT", "DEFIUSDT", "USDCUSDT", "BUSDUSDT", "TUSDUSDT", "FDUSDUSDT",
            "USDPUSDT", "DAIUSDT", "USDEUSDT", "EURUSDT", "USD1USDT", "PYUSDUSDT"}


@dataclass(frozen=True)
class Rules:
    pump: float = 0.30              # 3-day return that counts as a pump
    pump_days: int = 3
    regime: bool = True             # only while Bitcoin closes below its 200-day average
    hold: int = 10                  # days held, the entry day counting as day 1
    stop: Optional[float] = 0.16    # bought back this far above entry; None: no stop
    size: float = 0.10              # share of the account per trade (margin)
    slots: int = 10
    leverage: float = 1.0           # notional = size x leverage; above 1, a 1/leverage move liquidates
    cost_side: float = 0.001        # fee 0.05% + slippage 0.05%, each side
    min_history: int = 60
    min_volume: float = 10e6        # average daily dollar volume over 30 days
    start: date = date(2020, 1, 1)
    end: date = date(2026, 11, 30)


@dataclass
class Panel:
    open: pd.DataFrame
    high: pd.DataFrame
    low: pd.DataFrame
    close: pd.DataFrame
    volume: pd.DataFrame
    funding: pd.DataFrame           # per day: the sum of rates paid during that day (00:00 exclusive to 00:00)
    btc: pd.Series                  # Bitcoin's daily close

    @property
    def regime(self) -> pd.Series:
        """True where Bitcoin closed below its 200-day average."""
        return self.btc < self.btc.rolling(200).mean()


def build_panel(data: Dict[str, dict], spot_btc: Optional[pd.Series] = None) -> Panel:
    """Wide tables (days x contracts) from crypto_data.load()."""
    def wide(column):
        return pd.DataFrame({s: d["bars"][column] for s, d in data.items()}).sort_index()

    frames = {c: wide(c) for c in ("open", "high", "low", "close", "quote_volume")}
    days = frames["close"].index

    def daily_funding(series: pd.Series) -> pd.Series:
        if series.empty:
            return pd.Series(dtype=float)
        # A payment at exactly 00:00 belongs to the day that just ended.
        belongs = (series.index - pd.Timedelta(milliseconds=1)).normalize()
        return series.groupby(belongs).sum()

    funding = pd.DataFrame({s: daily_funding(d["funding"]) for s, d in data.items()}).reindex(days).fillna(0.0)
    btc = data["BTCUSDT"]["bars"]["close"] if "BTCUSDT" in data else pd.Series(dtype=float)
    if spot_btc is not None:  # the spot price before the perpetual existed
        first = btc.index[0] if len(btc) else spot_btc.index[-1] + pd.Timedelta(days=1)
        btc = pd.concat([spot_btc[spot_btc.index < first], btc]).sort_index()
    return Panel(frames["open"], frames["high"], frames["low"], frames["close"], frames["quote_volume"], funding,
                 btc.reindex(days.union(btc.index)).ffill())


def eligible(panel: Panel, day: pd.Timestamp, rules: Rules) -> pd.Index:
    """Contracts in the universe at `day`'s close: enough history and enough dollar volume."""
    closes = panel.close.loc[:day]
    history = closes.notna().sum()
    volume = panel.volume.loc[:day].tail(30).mean()
    ok = (history >= rules.min_history) & (volume >= rules.min_volume) & closes.iloc[-1].notna()
    return ok[ok].index.difference(list(EXCLUDED))


@dataclass
class Trade:
    symbol: str
    entry_day: pd.Timestamp
    entry: float
    qty: float                      # coins short
    margin: float                   # account money behind the trade
    prev: float                     # last mark
    days: int = 0
    pnl: float = 0.0                # before costs
    costs: float = 0.0
    funding: float = 0.0
    exit_day: Optional[pd.Timestamp] = None
    exit: Optional[float] = None
    reason: str = ""


@dataclass
class Result:
    equity: pd.Series
    trades: List[Trade] = field(default_factory=list)
    rules: Rules = Rules()

    @property
    def monthly(self) -> pd.Series:
        e = pd.concat([pd.Series([1.0], index=[self.equity.index[0] - pd.Timedelta(days=1)]), self.equity])
        return e.resample("ME").last().pct_change().dropna()


def run(panel: Panel, rules: Rules = Rules()) -> Result:
    days = panel.close.index[(panel.close.index >= pd.Timestamp(rules.start))]
    last_signal = pd.Timestamp(rules.end)
    regime = panel.regime.reindex(days).fillna(False)
    equity, curve = 1.0, {}
    open_trades: List[Trade] = []
    pending: List[tuple] = []        # (symbol, account share) decided at yesterday's close
    done: List[Trade] = []
    liquidation = 1.0 / rules.leverage if rules.leverage > 1 else None

    def close_trade(t: Trade, day, price, reason):
        t.exit_day, t.exit, t.reason = day, price, reason
        cost = t.qty * price * rules.cost_side
        t.costs += cost
        done.append(t)
        return -cost

    for i, day in enumerate(days):
        today = 0.0
        # Open yesterday's signals at today's open.
        for symbol, share in pending:
            price = panel.open.at[day, symbol] if symbol in panel.open else np.nan
            if not np.isfinite(price) or price <= 0:
                continue
            margin = share * equity
            t = Trade(symbol, day, price, margin * rules.leverage / price, margin, price)
            t.costs = t.qty * price * rules.cost_side
            today -= t.costs
            open_trades.append(t)
        pending = []
        # Mark, stop, liquidate or expire each open short.
        still = []
        for t in open_trades:
            o, h, c = (panel.open.at[day, t.symbol], panel.high.at[day, t.symbol], panel.close.at[day, t.symbol])
            if not np.isfinite(c):  # delisted: settled at its last close
                today += close_trade(t, day, t.prev, "delisted")
                continue
            t.days += 1
            levels = [(t.entry * (1 + rules.stop), "stop")] if rules.stop is not None else []
            if liquidation is not None:
                levels.append((t.entry * (1 + liquidation), "liquidated"))
            trigger = min(levels, key=lambda x: x[0]) if levels else None
            if trigger and h >= trigger[0]:
                price = max(o, trigger[0]) if t.days > 1 else trigger[0]  # a later day can open above it
                move = t.qty * (t.prev - price)
                if trigger[1] == "liquidated" or (liquidation is not None and price >= t.entry * (1 + liquidation)):
                    move = -t.margin - t.pnl  # the whole margin is lost, no more
                    t.pnl += move
                    today += move
                    t.exit_day, t.exit, t.reason = day, price, "liquidated"
                    done.append(t)
                    continue
                t.pnl += move
                today += move + close_trade(t, day, price, "stop")
                continue
            move = t.qty * (t.prev - c)
            fund = t.qty * c * panel.funding.at[day, t.symbol]  # shorts receive a positive rate
            t.pnl += move
            t.funding += fund
            today += move + fund
            t.prev = c
            if t.days >= rules.hold or i == len(days) - 1:
                today += close_trade(t, day, c, "expired" if t.days >= rules.hold else "end of data")
            else:
                still.append(t)
        open_trades = still
        equity += today
        if equity <= 0:  # the account is wiped out: it cannot owe more than it had, and trading ends
            for t in open_trades:
                t.exit_day, t.exit, t.reason = day, t.prev, "account wiped out"
                done.append(t)
            open_trades = []
            curve.update({d: 0.0 for d in days[i:]})
            break
        curve[day] = equity
        # Today's close: new signals for tomorrow's open.
        if day > last_signal or i == len(days) - 1 or (rules.regime and not regime.get(day, False)):
            continue
        free = rules.slots - len(open_trades)
        if free <= 0:
            continue
        held = {t.symbol for t in open_trades}
        universe = eligible(panel, day, rules).difference(list(held))
        before = panel.close.index[panel.close.index.get_loc(day) - rules.pump_days]
        rise = (panel.close.loc[day, universe] / panel.close.loc[before, universe] - 1).dropna()
        picks = rise[rise >= rules.pump].sort_values(ascending=False).index[:free]
        pending = [(s, rules.size) for s in picks]
    return Result(pd.Series(curve), done, rules)


def control(panel: Panel, rules: Rules = Rules()) -> pd.Series:
    """Daily returns of shorting every coin in the universe, equal weight, while the filter is on.
    Decided at a close, held from the next open to the open after, rebalanced daily."""
    days = panel.close.index[(panel.close.index >= pd.Timestamp(rules.start))]
    regime = panel.regime.reindex(days).fillna(False)
    out, weights = {}, pd.Series(dtype=float)
    for i in range(1, len(days) - 1):
        decided, day, after = days[i - 1], days[i], days[i + 1]
        on = (not rules.regime or regime.get(decided, False)) and decided <= pd.Timestamp(rules.end)
        names = eligible(panel, decided, rules) if on else pd.Index([])
        new = pd.Series(1.0 / len(names), index=names) if len(names) else pd.Series(dtype=float)
        turnover = new.subtract(weights, fill_value=0.0).abs().sum()
        weights = new
        if not len(names):
            out[day] = -turnover * rules.cost_side
            continue
        start = panel.open.loc[day, names]
        finish = panel.open.loc[after, names].fillna(panel.close.loc[day, names])
        move = (finish / start - 1).replace([np.inf, -np.inf], np.nan).fillna(0.0)
        out[day] = float(-(new * move).sum() + (new * panel.funding.loc[day, names]).sum()
                         - turnover * rules.cost_side)
    return pd.Series(out)


def monthly_of(daily: pd.Series) -> pd.Series:
    return (1 + daily).resample("ME").prod() - 1


def trade_summary(result: Result) -> dict:
    trades = result.trades
    if not trades:
        return {"trades": 0}
    net = pd.Series([t.pnl + t.funding - t.costs for t in trades])
    returns = pd.Series([-(t.exit / t.entry - 1) for t in trades])  # the short's price return
    reasons = pd.Series([t.reason for t in trades]).value_counts()
    total = float(net.sum())
    return {"trades": len(trades), "winners": float((net > 0).mean()),
            "stopped": float(reasons.get("stop", 0) / len(trades)),
            "liquidated": float(reasons.get("liquidated", 0) / len(trades)),
            "best_trade": float(returns.max()), "worst_trade": float(returns.min()),
            "largest_trade_share_of_profit": float(net.max() / total) if total > 0 else None,
            "funding_received": float(sum(t.funding for t in trades)),
            "costs_paid": float(sum(t.costs for t in trades)), "net_profit": total}


VARIANTS = {
    "Primary: pumps, BTC downtrend, 16% stop, 10 days, 1x": Rules(),
    "No Bitcoin filter": Rules(regime=False),
    "Hold 5 days": Rules(hold=5),
    "Hold 20 days": Rules(hold=20),
    "No stop": Rules(stop=None),
    "At 10x leverage (risk illustration)": Rules(leverage=10.0),
    "At 20x leverage (risk illustration)": Rules(leverage=20.0),
}


def report(panel: Panel, data_fingerprint: str = "") -> dict:
    results = {name: run(panel, rules) for name, rules in VARIANTS.items()}
    primary = results[next(iter(VARIANTS))]
    main = primary.monthly
    ctrl = monthly_of(control(panel)).reindex(main.index).fillna(0.0)
    btc = panel.btc.loc[str(Rules().start):str(Rules().end)].resample("ME").last().pct_change().dropna()
    s = stats(main)
    difference = stats(main - ctrl)
    verdict = "passes" if s and s["annual_return"] > 0 and (s["t_stat"] or 0) >= 2 else "fails"
    strong = (verdict == "passes" and difference and difference["annual_return"] > 0
              and (difference["t_stat"] or 0) >= 2)
    years = main.groupby(main.index.year)
    return {
        "rules": {k: str(v) for k, v in Rules().__dict__.items()},
        "data_sha256": data_fingerprint,
        "period": [str(main.index[0].date()), str(main.index[-1].date())] if len(main) else None,
        "contracts": int(panel.close.shape[1]),
        "verdict": verdict, "strong_evidence": bool(strong),
        "variants": {name: {**stats(r.monthly), **trade_summary(r)} for name, r in results.items()},
        "control": stats(ctrl), "primary_minus_control": difference,
        "btc_buy_and_hold": stats(btc),
        "by_year": {int(y): {"primary": float((1 + g).prod() - 1),
                             "control": float((1 + ctrl[g.index]).prod() - 1),
                             "trades": sum(1 for t in primary.trades if t.entry_day.year == y)}
                    for y, g in years},
        "days_in_downtrend": float(panel.regime.loc[str(Rules().start):str(Rules().end)].mean()),
        "best_trades": [{"symbol": t.symbol, "entry_day": str(t.entry_day.date()),
                         "net": round(t.pnl + t.funding - t.costs, 4)}
                        for t in sorted(primary.trades, key=lambda t: t.pnl + t.funding - t.costs)[-5:]],
    }, primary, ctrl


def markdown(rep: dict) -> str:
    pct = lambda x: "–" if x is None else f"{x:+.1%}"  # noqa: E731
    num = lambda x: "–" if x is None else f"{x:.2f}"  # noqa: E731
    share = lambda x: "–" if x is None else f"{x:.0%}"  # noqa: E731

    def row(name, s):
        if not s or "annual_return" not in s:
            return f"| {name} | – | – | – | – | – | – | – | – |"
        return (f"| {name} | {pct(s['annual_return'])} | {pct(s['annual_volatility'])} | {num(s['sharpe'])} | "
                f"{num(s['t_stat'])} | {pct(s['max_drawdown'])} | {s.get('trades', '–')} | "
                f"{share(s.get('stopped'))} | {share(s.get('liquidated'))} |")

    head = ["| Series | Annual return | Volatility | Sharpe | t-stat | Worst fall | Trades | Stopped | Liquidated |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    p = rep["variants"][next(iter(rep["variants"]))]
    lines = ["# Short crypto pumps while Bitcoin is in a downtrend: historical test", "",
             "Pre-registered in `short_crypto_pumps.md`. Research output, not investment advice.", "",
             f"Period: {rep['period'][0]} to {rep['period'][1]}, monthly returns. Binance USDT-margined perpetuals, "
             f"{rep['contracts']} contracts including delisted ones. Data SHA-256 `{rep['data_sha256'][:16]}…`. "
             f"Bitcoin was below its 200-day average on {rep['days_in_downtrend']:.0%} of days.", "",
             f"Verdict on the primary test: **{rep['verdict']}** (needs a positive return after costs and funding "
             f"with a t-statistic of at least 2). Strong evidence (also beats the control with t ≥ 2): "
             f"**{'yes' if rep['strong_evidence'] else 'no'}**.", "", *head]
    lines += [row(name, s) for name, s in rep["variants"].items()]
    lines += [row("Control: short every coin while BTC is in a downtrend", rep["control"]),
              row("Primary minus control", rep["primary_minus_control"]),
              row("Bitcoin, bought and held (context)", rep["btc_buy_and_hold"]),
              "", "| Year | Primary | Control | Trades |", "|---|---:|---:|---:|"]
    lines += [f"| {y} | {pct(v['primary'])} | {pct(v['control'])} | {v['trades']} |" for y, v in rep["by_year"].items()]
    lines += ["", f"Primary trades: {p.get('trades', 0)}; winners {share(p.get('winners'))}; best trade "
              f"{pct(p.get('best_trade'))}, worst {pct(p.get('worst_trade'))} (price return of the short). "
              f"Largest single trade's share of the total profit: {share(p.get('largest_trade_share_of_profit'))}. "
              f"Funding received: {pct(p.get('funding_received'))} of the starting account; costs paid: "
              f"{pct(p.get('costs_paid'))}.", "",
              "The leveraged rows illustrate risk only: each trade puts 10% of the account at risk as margin, and "
              "a move of 1 ÷ leverage against it loses all of that margin.", "",
              "Known biases (see the pre-registration): coins never listed on Binance futures are missing; stops and "
              "liquidations are checked against daily highs; exchange failure is not modelled."]
    return "\n".join(lines) + "\n"
