"""
Portfolio performance and risk analytics, for the API and dashboard.

Two kinds of numbers:

* Realised, from the portfolio's own daily equity: return, volatility,
  Sharpe, drawdowns, historical VaR and CVaR, beta and alpha to the benchmark.
* Expected, from today's holdings and the last 60 days of asset returns:
  volatility, parametric VaR, each asset's share of total risk, and the
  correlations between holdings. These exist from the first day, before
  the portfolio has much history of its own.

VaR (value at risk) at 95%: the one-day loss exceeded on 5% of days.
CVaR (expected shortfall): the average loss on those worst 5% of days.
"""

from datetime import timedelta
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from src.utils import metrics

TRADING_DAYS = 252
Z_95 = 1.6448536269514722
MIN_DAYS = 20  # fewer realised days than this: realised risk numbers are not shown
ALPHA_MIN_DAYS = 252  # alpha is a yearly return: with less than a year of days it is mostly noise
ALPHA_LAGS = 10  # days over which the alpha t-score allows returns to be related
RISK_FREE_SERIES = "DTB3"  # FRED: 3-month Treasury bill, % a year


def performance(values: List[float], risk_free=0.0) -> dict:
    """`risk_free`: annual rate as a fraction, one number or one per return (len(values) - 1)."""
    if len(values) < 3:
        return {}
    return {"total_return": metrics.total_return(values), "cagr": metrics.cagr(values),
            "volatility": metrics.annualized_volatility(values),
            "sharpe": metrics.sharpe_ratio(values, risk_free_rate=risk_free),
            "sortino": metrics.sortino_ratio(values, risk_free_rate=risk_free),
            "max_drawdown": metrics.max_drawdown(values),
            "calmar": metrics.calmar_ratio(values), "win_rate": metrics.win_rate(values)}


def risk_free_daily(fetch: Optional[Callable[[str, str, str], pd.Series]],
                    days: pd.DatetimeIndex) -> Tuple[pd.Series, Optional[str]]:
    """The 3-month T-bill rate as a daily return for each of `days`: the rate known at the
    previous close, divided by 252. Zero, with a note why, if it cannot be loaded."""
    zero = pd.Series(0.0, index=days)
    if fetch is None:
        return zero, "No risk-free rate source is configured: Sharpe and Sortino use 0%, which flatters " \
                     "every strategy alike when cash pays interest."
    try:
        start = (days[0] - timedelta(days=21)).date().isoformat()
        rates = fetch(RISK_FREE_SERIES, start, days[-1].date().isoformat()).dropna()
    except Exception as exc:  # the evaluation still runs; the report says so
        return zero, f"The T-bill rate could not be loaded ({type(exc).__name__}): Sharpe and Sortino use 0%."
    if rates.empty:
        return zero, "No T-bill rates for the period: Sharpe and Sortino use 0%."
    known = rates.reindex(rates.index.union(days)).ffill().shift(1).reindex(days).bfill()
    return (known / 100.0 / TRADING_DAYS).astype(float), None


def alpha_and_t(returns: np.ndarray, benchmark: np.ndarray) -> Tuple[float, Optional[float]]:
    """Alpha a year and its t-score, from daily returns above cash.

    Alpha is the average return left after beta times the benchmark's. The
    t-score is alpha divided by its Newey-West standard error, which allows
    for uneven volatility and for days related to the ones just before.
    """
    x = np.column_stack([np.ones(len(benchmark)), benchmark])
    coefficients = np.linalg.lstsq(x, returns, rcond=None)[0]
    scores = x * (returns - x @ coefficients)[:, None]
    middle = scores.T @ scores
    for lag in range(1, ALPHA_LAGS + 1):
        related = scores[lag:].T @ scores[:-lag]
        middle += (1 - lag / (ALPHA_LAGS + 1)) * (related + related.T)
    inverse = np.linalg.inv(x.T @ x)
    error = float(np.sqrt((inverse @ middle @ inverse)[0, 0]))
    alpha = float(coefficients[0])
    # An error of about zero: the portfolio is the benchmark, and a t-score means nothing.
    return alpha * TRADING_DAYS, alpha / error if error > 1e-12 else None


def realised_risk(curve: List[dict], benchmark: Optional[pd.Series], risk_free: Optional[pd.Series] = None) -> dict:
    """VaR, CVaR, beta, alpha and series from the portfolio's own equity curve.

    `risk_free`: daily T-bill returns (risk_free_daily). Without them there is no alpha."""
    if len(curve) < 2:
        return {"days": len(curve)}
    frame = pd.DataFrame(curve)
    equity = pd.Series(frame["equity"].to_numpy(), index=pd.to_datetime(frame["date"]))
    returns = equity.pct_change().dropna()
    result = {
        "days": len(curve),
        "drawdown_series": [{"date": d, "drawdown": -float(x)} for d, x in zip(frame["date"], frame["drawdown"])],
        "rolling_volatility": [
            {"date": d.date().isoformat(), "volatility": float(v)}
            for d, v in (returns.rolling(MIN_DAYS).std() * np.sqrt(TRADING_DAYS)).dropna().items()],
    }
    if len(returns) >= MIN_DAYS:
        cutoff = returns.quantile(0.05)
        result.update(var_95=float(-cutoff), cvar_95=float(-returns[returns <= cutoff].mean()),
                      worst_day=float(-returns.min()), best_day=float(returns.max()))
    if benchmark is not None and len(returns) >= MIN_DAYS:
        bench = benchmark.pct_change().reindex(returns.index).dropna()
        joined = pd.concat([returns, bench], axis=1, join="inner").dropna()
        if len(joined) >= MIN_DAYS and joined.iloc[:, 1].var() > 0:
            cov = np.cov(joined.iloc[:, 0], joined.iloc[:, 1])
            result["beta"] = float(cov[0, 1] / cov[1, 1])
            result["correlation_to_benchmark"] = float(joined.corr().iloc[0, 1])
            active = joined.iloc[:, 0] - joined.iloc[:, 1]
            tracking = float(active.std(ddof=1) * np.sqrt(TRADING_DAYS))
            result["tracking_error"] = tracking
            result["information_ratio"] = float(active.mean() * TRADING_DAYS / tracking) if tracking > 0 else None
            if risk_free is not None and len(joined) >= ALPHA_MIN_DAYS:
                cash = risk_free.reindex(joined.index).to_numpy()
                result["alpha"], result["alpha_t"] = alpha_and_t(joined.iloc[:, 0].to_numpy() - cash,
                                                                 joined.iloc[:, 1].to_numpy() - cash)
    return result


def trading_activity(curve: List[dict], totals: List[dict], positions: List[dict], initial_cash: float,
                     income: Optional[List[dict]] = None) -> dict:
    """Turnover, costs and where the profit came from, from the ledger itself.

    Each asset's profit is its value now minus the net cash paid for it
    (fill prices include slippage) plus the dividends it paid. With interest
    on cash added and commissions subtracted, these add up exactly to the
    portfolio's profit since it started in cash.
    """
    if not curve:
        return {"days": 0}
    equity = [initial_cash] + [row["equity"] for row in curve]
    years = len(curve) / TRADING_DAYS
    mean_equity = float(np.mean(equity))
    value_now = {p["symbol"]: float(p["value"]) for p in positions}
    commission = float(sum(t["commission"] or 0.0 for t in totals))
    slippage = float(sum(t["slippage"] or 0.0 for t in totals))
    traded = float(sum(t["traded"] or 0.0 for t in totals))
    profit = equity[-1] - initial_cash
    dividends = {r["symbol"]: float(r["amount"]) for r in income or [] if r["kind"] == "dividend"}
    interest = float(sum(r["amount"] for r in income or [] if r["kind"] == "interest"))
    by_asset = []
    for symbol in sorted(set(value_now) | {t["symbol"] for t in totals} | set(dividends)):
        net_paid = next((float(t["net_paid"] or 0.0) for t in totals if t["symbol"] == symbol), 0.0)
        gain = value_now.get(symbol, 0.0) - net_paid + dividends.get(symbol, 0.0)
        by_asset.append({"symbol": symbol, "profit": gain, "return_contribution": gain / initial_cash,
                         "dividends": dividends.get(symbol, 0.0), "value_now": value_now.get(symbol, 0.0)})
    by_asset.sort(key=lambda r: r["profit"], reverse=True)
    return {
        "days": len(curve), "profit": profit, "traded": traded,
        "turnover_per_year": traded / mean_equity / years if years else None,
        "commission": commission, "slippage": slippage, "interest": interest,
        "dividends": float(sum(dividends.values())),
        "cost_drag_per_year": (commission + slippage) / mean_equity / years if years else None,
        "by_asset": by_asset,  # profits here + interest - commission = profit
    }


def expected_risk(weights: Dict[str, float], prices: pd.DataFrame, asset_classes: Dict[str, str],
                  equity: float, window: int = 60) -> dict:
    """Forward-looking risk of today's holdings from recent asset returns."""
    held = {s: w for s, w in weights.items() if abs(w) > 1e-9 and s in prices.columns}
    exposure: Dict[str, float] = {}
    for symbol, w in held.items():
        cls = asset_classes.get(symbol, "other")
        exposure[cls] = exposure.get(cls, 0.0) + w
    result = {"weights": held, "cash_weight": 1.0 - sum(held.values()),
              "exposure_by_class": exposure}
    if not held or len(prices) < 21:
        return result
    returns = prices[list(held)].pct_change().dropna().iloc[-window:]
    cov = returns.cov().to_numpy()
    w = np.array(list(held.values()))
    variance = float(w @ cov @ w)
    vol_daily = float(np.sqrt(max(variance, 0.0)))
    contributions = (w * (cov @ w)) / variance if variance > 0 else np.zeros_like(w)
    corr = returns.corr()
    result.update(
        expected_volatility=vol_daily * np.sqrt(TRADING_DAYS),
        parametric_var_95=Z_95 * vol_daily,
        parametric_var_95_cash=Z_95 * vol_daily * equity,
        risk_contribution={s: float(c) for s, c in zip(held, contributions)},
        correlation={"symbols": list(corr.columns), "matrix": corr.round(4).to_numpy().tolist()},
    )
    return result
