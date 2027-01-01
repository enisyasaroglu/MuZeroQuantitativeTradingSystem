"""
Risk across all portfolios, for the Risk section of the app.

For each portfolio:

  limits     how much of each risk limit is used today. Loss limits (drawdown,
             the day's loss) are flagged "warn" from 75% and "breach" at 100%:
             approaching them is the danger. Allocation limits (largest
             position, gross exposure, class caps, volatility target) are
             enforced before every trade, so being at one is normal; they are
             flagged only when holdings have drifted past the limit since.
  measures   realised VaR/CVaR from its own equity, expected volatility and
             VaR of today's holdings (analytics.py)
  scenarios  today's holdings under instant shocks by asset class, and under
             the asset moves of past crises (holdings fixed through the
             crisis, no rebalancing, so a rough first-order estimate)

Nothing here changes a portfolio; the controls (pause, kill switch, limits)
are the existing audited endpoints.
"""

from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from src.service.analytics import expected_risk, realised_risk
from src.service.config import PortfolioConfig
from src.service.evaluation import STRESS_EVENTS
from src.service.universe import ASSET_CLASSES

WARN_AT = 0.75        # share of a loss limit at which it is flagged
DRIFT_TOLERANCE = 0.005  # an allocation 0.5 points over its limit counts as past it

# Instant moves by asset class; classes not named are unchanged.
SHOCKS = (
    ("Equity crash", "Stocks fall 20% at once", {"equity": -0.20}),
    ("Rate shock", "Bonds fall 10% (long yields up about 1.5 points)", {"bond": -0.10}),
    ("Stocks and bonds fall together", "Stocks -20% and bonds -12%, as in 2022", {"equity": -0.20, "bond": -0.12}),
    ("Gold slump", "Gold and commodities fall 15%", {"commodity": -0.15}),
    ("Broad sell-off", "Every asset falls 10%", {"equity": -0.10, "bond": -0.10, "commodity": -0.10}),
)

# Recorded with the risk events but not rules firing: stock splits, corrected prices, a trained
# model that is out of date, differences between the ledger and a broker account, and the
# drawdown limit's new start after the kill switch is released (shown on the portfolio page).
BOOKKEEPING = ("split", "price_corrected", "model_outdated", "reconcile", "order_unfilled", "peak_reset")


def usage(rule: str, label: str, value: float, limit: Optional[float], kind: str = "loss") -> Optional[dict]:
    if limit is None or limit <= 0:
        return None
    used = max(value, 0.0) / limit
    if kind == "loss":
        status = "breach" if used >= 1.0 else "warn" if used >= WARN_AT else "ok"
    else:
        status = "breach" if value > limit + DRIFT_TOLERANCE else "ok"
    return {"rule": rule, "label": label, "kind": kind, "value": float(value), "limit": float(limit),
            "usage": float(used), "status": status}


def limit_usage(config: PortfolioConfig, drawdown: float, day_return: Optional[float],
                weights: Dict[str, float], expected_volatility: Optional[float]) -> List[dict]:
    limits = config.risk
    rows = [
        usage("max_drawdown", "Drawdown from peak", drawdown, limits.max_drawdown),
        usage("max_daily_loss", "Latest day's loss", -(day_return or 0.0), limits.max_daily_loss),
        usage("max_weight", "Largest position", max(weights.values(), default=0.0), limits.max_weight, "allocation"),
        usage("max_gross_exposure", "Gross exposure", sum(abs(w) for w in weights.values()),
              limits.max_gross_exposure, "allocation"),
    ]
    for asset_class, cap in sorted(limits.class_limits.items()):
        exposure = sum(w for s, w in weights.items() if ASSET_CLASSES.get(s, "other") == asset_class)
        rows.append(usage("class_limit", f"{asset_class.capitalize()} exposure", exposure, cap, "allocation"))
    if limits.target_volatility and expected_volatility is not None:
        rows.append(usage("target_volatility", "Expected volatility", expected_volatility, limits.target_volatility,
                          "allocation"))
    return [r for r in rows if r is not None]


def shock_scenarios(weights: Dict[str, float]) -> List[dict]:
    results = []
    for name, description, moves in SHOCKS:
        change = sum(w * moves.get(ASSET_CLASSES.get(s, "other"), 0.0) for s, w in weights.items())
        results.append({"name": name, "description": description, "kind": "shock", "return": float(change)})
    return results


def historical_scenarios(weights: Dict[str, float], prices: pd.DataFrame) -> List[dict]:
    """Today's holdings through past crises; skipped where prices do not cover the event."""
    results = []
    held = [s for s, w in weights.items() if abs(w) > 1e-9]
    if not held:
        return results
    for name, start, end, description in STRESS_EVENTS:
        window = prices.reindex(columns=held).loc[pd.Timestamp(start):pd.Timestamp(end)]
        before = prices.reindex(columns=held).loc[:pd.Timestamp(start)].iloc[:-1]
        if window.empty or before.empty or window.iloc[-1].isna().any() or before.iloc[-1].isna().any():
            results.append({"name": name, "description": description, "kind": "history", "start": start,
                            "end": end, "return": None, "note": "no prices for every holding in this period"})
            continue
        moves = window.iloc[-1] / before.iloc[-1] - 1.0
        change = float(sum(weights[s] * moves[s] for s in held))
        worst = moves.idxmin()
        results.append({"name": name, "description": description, "kind": "history", "start": start, "end": end,
                        "return": change, "worst_holding": {"symbol": worst, "return": float(moves[worst])}})
    return results


def portfolio_risk(portfolio: dict, config: PortfolioConfig, curve: List[dict], positions: List[dict],
                   prices: pd.DataFrame, events: List[dict]) -> dict:
    equity = curve[-1]["equity"] if curve else config.initial_cash
    weights = {p["symbol"]: p["value"] / equity for p in positions} if equity > 0 else {}
    day_return = curve[-1]["equity"] / curve[-2]["equity"] - 1.0 if len(curve) >= 2 else None
    drawdown = curve[-1]["drawdown"] if curve else 0.0
    held_prices = prices.reindex(columns=list(config.tickers)).dropna(how="all").ffill()
    if curve:
        held_prices = held_prices.loc[:pd.Timestamp(curve[-1]["date"])]
    expected = expected_risk(weights, held_prices.dropna(), ASSET_CLASSES, equity)
    benchmark = prices["SPY"].dropna() if "SPY" in prices else None
    realised = realised_risk(curve, benchmark)
    for key in ("drawdown_series", "rolling_volatility"):
        realised.pop(key, None)
    limits = limit_usage(config, drawdown, day_return, weights, expected.get("expected_volatility"))
    by_rule = pd.Series([e["rule"] for e in events], dtype=object).value_counts().to_dict()
    return {
        "portfolio_id": portfolio["portfolio_id"], "strategy": portfolio["strategy"],
        "active": bool(portfolio["active"]), "kill_switch": bool(portfolio["kill_switch"]),
        "kill_reason": portfolio["kill_reason"], "last_date": curve[-1]["date"] if curve else None,
        "equity": float(equity), "day_return": day_return, "drawdown": float(drawdown),
        "weights": {s: float(w) for s, w in sorted(weights.items(), key=lambda kv: -kv[1])},
        "cash_weight": float(1.0 - sum(weights.values())),
        "exposure_by_class": expected.get("exposure_by_class", {}),
        "limits": limits,
        "status": "breach" if any(r["status"] == "breach" for r in limits) or portfolio["kill_switch"]
        else "warn" if any(r["status"] == "warn" for r in limits) else "ok",
        "measures": {"expected_volatility": expected.get("expected_volatility"),
                     "var_95": expected.get("parametric_var_95"), "var_95_cash": expected.get("parametric_var_95_cash"),
                     "realised_var_95": realised.get("var_95"), "realised_cvar_95": realised.get("cvar_95"),
                     "beta": realised.get("beta"), "risk_contribution": expected.get("risk_contribution", {})},
        "scenarios": shock_scenarios(weights) + historical_scenarios(weights, prices),
        "events_30_days": {k: int(v) for k, v in by_rule.items()},
        "risk_settings": config.risk.__dict__,
    }


def overview(store, today: Optional[str] = None) -> dict:
    """Risk of every portfolio, totals, and the latest risk events across portfolios."""
    portfolios = store.list_portfolios()
    tickers = sorted({t for p in portfolios for t in store.portfolio_config(p["portfolio_id"]).tickers} | {"SPY"})
    adjusted, _ = store.load_prices(tickers, "1990-01-01", today or "2100-01-01")
    rows = []
    for p in portfolios:
        pid = p["portfolio_id"]
        curve = store.equity_curve(pid)
        cutoff = (pd.Timestamp(curve[-1]["date"]) - pd.Timedelta(days=30)).date().isoformat() if curve else ""
        events = [e for e in store.recent_risk_events(pid, limit=500)
                  if e["date"] >= cutoff and e["rule"] not in BOOKKEEPING]
        rows.append(portfolio_risk(p, store.portfolio_config(pid), curve, store.latest_positions(pid),
                                   adjusted, events))
    total = sum(r["equity"] for r in rows)
    var_cash = [r["measures"]["var_95_cash"] for r in rows if r["measures"]["var_95_cash"] is not None]
    return {
        "portfolios": rows,
        "totals": {"portfolios": len(rows), "equity": total,
                   "var_95_cash_sum": float(np.sum(var_cash)) if var_cash else None,
                   "breaches": sum(r["status"] == "breach" for r in rows),
                   "warnings": sum(r["status"] == "warn" for r in rows),
                   "kill_switches": sum(r["kill_switch"] for r in rows),
                   "paused": sum(not r["active"] for r in rows)},
        "events": [e for e in store.recent_risk_events_all(limit=100) if e["rule"] not in BOOKKEEPING],
        "warn_at": WARN_AT,
    }
