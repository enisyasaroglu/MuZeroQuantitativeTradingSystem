"""
Trade planner for trades placed by hand: position size from risk, and a check
against the trader's own written rules before the trade is placed.

The core formula:

    position size = (account x risk per trade) / distance to the stop

so a stop-out loses the planned amount whatever the leverage. Leverage only
changes the margin put up, never the size.

Checks, each "ok", "warn" or "block":

1. Risk per trade: the risk asked for is within the rule.
2. Position cap: the position is cut to `max_position` of the account
   (the trade then risks less than planned).
3. Leverage: at most `max_leverage`.
4. Trades this week (Monday to Sunday): fewer than `max_trades_per_week`.
5. Daily loss: trades closed today have not lost `daily_loss_limit`.
6. Cooling off: within `cooldown_days` of a win of `big_win` or more of the
   account, the risk is halved: no size increase after a big win.
7. Reward to risk: a target at least `min_reward_risk` times the stop distance.

The journal keeps every planned trade, with the checks as they were, so rule
breaches stay on the record. Pure functions: storage is in store.py.
"""

from dataclasses import asdict, dataclass, fields
from datetime import date, timedelta
from typing import List, Optional

DIRECTIONS = ("long", "short")


@dataclass(frozen=True)
class TradeRules:
    account_size: float = 10_000.0
    currency: str = "GBP"
    risk_per_trade: float = 0.01      # fraction of the account lost if the stop is hit
    max_position: float = 0.10        # largest position, as a fraction of the account
    max_leverage: float = 1.0         # 1 = no leverage
    max_trades_per_week: int = 5
    daily_loss_limit: float = 0.03    # stop for the day after losing this much
    big_win: float = 0.05             # a win this large starts a cooling-off period
    cooldown_days: int = 3            # 0 = no cooling-off
    min_reward_risk: float = 1.5

    def validate(self) -> "TradeRules":
        if self.account_size <= 0:
            raise ValueError("account size must be above 0")
        for name in ("risk_per_trade", "max_position", "daily_loss_limit", "big_win"):
            if not 0 < getattr(self, name) <= 1:
                raise ValueError(f"{name} must be between 0 and 1")
        if self.max_leverage < 1:
            raise ValueError("max_leverage must be at least 1")
        if self.max_trades_per_week < 1 or self.cooldown_days < 0 or self.min_reward_risk < 0:
            raise ValueError("trades per week must be at least 1; cooldown and reward to risk not negative")
        return self

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, record: dict) -> "TradeRules":
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in record.items() if k in known})


@dataclass(frozen=True)
class PlanRequest:
    symbol: str
    direction: str
    entry: float
    stop: float
    target: Optional[float] = None
    leverage: float = 1.0
    risk_per_trade: Optional[float] = None  # default: the rule's


@dataclass(frozen=True)
class Check:
    rule: str
    status: str   # ok, warn or block
    detail: str


@dataclass(frozen=True)
class Plan:
    units: float
    position_value: float
    margin: float
    risk_amount: float        # lost if the stop is hit, after any cap
    stop_distance: float      # fraction of the entry price
    reward_risk: Optional[float]
    verdict: str              # ok, warn or block
    checks: List[Check]


def _money(rules: TradeRules, value: float) -> str:
    return f"{value:,.0f} {rules.currency}"


def plan_trade(req: PlanRequest, rules: TradeRules, journal: List[dict], today: date) -> Plan:
    """Size a trade and check it. `journal` is the trades already recorded (store.trades())."""
    if req.direction not in DIRECTIONS:
        raise ValueError("direction must be long or short")
    if req.entry <= 0 or req.stop <= 0:
        raise ValueError("entry and stop must be above 0")
    sign = 1 if req.direction == "long" else -1
    if sign * (req.entry - req.stop) <= 0:
        raise ValueError(f"for a {req.direction} trade the stop must be {'below' if sign > 0 else 'above'} the entry")
    if req.target is not None and sign * (req.target - req.entry) <= 0:
        raise ValueError(f"for a {req.direction} trade the target must be {'above' if sign > 0 else 'below'} the entry")
    if req.leverage < 1:
        raise ValueError("leverage must be at least 1")

    checks: List[Check] = []
    account = rules.account_size
    risk = rules.risk_per_trade if req.risk_per_trade is None else req.risk_per_trade
    if risk > rules.risk_per_trade + 1e-12:
        checks.append(Check("risk_per_trade", "block",
                            f"{risk:.2%} of the account is above your rule of {rules.risk_per_trade:.2%}"))
    else:
        checks.append(Check("risk_per_trade", "ok", f"risking {risk:.2%} of the account"))

    win = _recent_big_win(rules, journal, today)
    if win:
        risk /= 2
        checks.append(Check("cooling_off", "warn",
                            f"a win of {_money(rules, win['pnl'])} on {win['closed_on']}: risk halved to {risk:.2%} "
                            f"until {date.fromisoformat(win['closed_on']) + timedelta(days=rules.cooldown_days)}"))

    per_unit = abs(req.entry - req.stop)
    units = account * risk / per_unit
    cap = account * rules.max_position
    if units * req.entry > cap + 1e-9:
        planned = account * risk
        units = cap / req.entry
        checks.append(Check("max_position", "warn",
                            f"position cut to {rules.max_position:.0%} of the account ({_money(rules, cap)}); "
                            f"the stop now loses {_money(rules, units * per_unit)} "
                            f"instead of {_money(rules, planned)}"))
    else:
        checks.append(Check("max_position", "ok", f"position is {units * req.entry / account:.1%} of the account"))

    if req.leverage > rules.max_leverage + 1e-12:
        checks.append(Check("max_leverage", "block",
                            f"x{req.leverage:g} is above your limit of x{rules.max_leverage:g}"))
    else:
        checks.append(Check("max_leverage", "ok", f"x{req.leverage:g}"))

    monday = today - timedelta(days=today.weekday())
    this_week = sum(1 for t in journal if monday <= date.fromisoformat(t["opened_on"]) <= today)
    if this_week >= rules.max_trades_per_week:
        checks.append(Check("trades_per_week", "block",
                            f"{this_week} trades already this week; your limit is {rules.max_trades_per_week}"))
    else:
        checks.append(Check("trades_per_week", "ok",
                            f"trade {this_week + 1} of {rules.max_trades_per_week} this week"))

    lost_today = sum(t["pnl"] for t in journal if t.get("closed_on") == today.isoformat() and t.get("pnl") is not None)
    if lost_today <= -rules.daily_loss_limit * account:
        checks.append(Check("daily_loss", "block",
                            f"{_money(rules, -lost_today)} lost today; your limit is {rules.daily_loss_limit:.0%} "
                            "of the account. Stop for the day."))
    else:
        checks.append(Check("daily_loss", "ok", f"today's closed result {_money(rules, lost_today)}"))

    reward_risk = None if req.target is None else abs(req.target - req.entry) / per_unit
    if reward_risk is None:
        checks.append(Check("reward_risk", "warn", "no target set: decide where you take profit before entering"))
    elif reward_risk < rules.min_reward_risk:
        checks.append(Check("reward_risk", "warn",
                            f"target is {reward_risk:.1f}x the risk; your rule is at least {rules.min_reward_risk:g}x"))
    else:
        checks.append(Check("reward_risk", "ok", f"target is {reward_risk:.1f}x the risk"))

    statuses = {c.status for c in checks}
    verdict = "block" if "block" in statuses else "warn" if "warn" in statuses else "ok"
    value = units * req.entry
    return Plan(units=units, position_value=value, margin=value / req.leverage, risk_amount=units * per_unit,
                stop_distance=per_unit / req.entry, reward_risk=reward_risk, verdict=verdict, checks=checks)


def _recent_big_win(rules: TradeRules, journal: List[dict], today: date) -> Optional[dict]:
    if rules.cooldown_days == 0:
        return None
    start = today - timedelta(days=rules.cooldown_days)
    wins = [t for t in journal if t.get("pnl") is not None and t["pnl"] >= rules.big_win * rules.account_size
            and start < date.fromisoformat(t["closed_on"]) <= today]
    return max(wins, key=lambda t: t["closed_on"]) if wins else None


def trade_pnl(direction: str, entry: float, exit_price: float, units: float, fees: float = 0.0) -> float:
    return (exit_price - entry) * units * (1 if direction == "long" else -1) - fees


def journal_stats(journal: List[dict]) -> dict:
    """What the record says: win rate, average win against average loss, results in R
    (the profit or loss divided by the amount risked), and how often the rules were broken."""
    closed = [t for t in journal if t.get("pnl") is not None]
    wins = [t["pnl"] for t in closed if t["pnl"] > 0]
    losses = [t["pnl"] for t in closed if t["pnl"] <= 0]
    r = [t["pnl"] / t["risk_amount"] for t in closed if t["risk_amount"] > 0]
    avg_win = sum(wins) / len(wins) if wins else None
    avg_loss = sum(losses) / len(losses) if losses else None
    return {
        "trades": len(journal),
        "open": len(journal) - len(closed),
        "closed": len(closed),
        "win_rate": len(wins) / len(closed) if closed else None,
        "avg_win": avg_win,
        "avg_loss": avg_loss,
        "payoff": avg_win / -avg_loss if avg_win is not None and avg_loss else None,
        "avg_r": sum(r) / len(r) if r else None,
        "total_pnl": sum(t["pnl"] for t in closed),
        "rule_breaks": sum(1 for t in journal if t["verdict"] == "block"),
    }
