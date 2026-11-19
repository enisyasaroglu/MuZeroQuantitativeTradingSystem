"""
Portfolio performance and risk analytics, for the API and dashboard.

Two kinds of numbers:

* Realised, from the portfolio's own daily equity: return, volatility,
  Sharpe, drawdowns, historical VaR and CVaR, beta to the benchmark.
* Expected, from today's holdings and the last 60 days of asset returns:
  volatility, parametric VaR, each asset's share of total risk, and the
  correlations between holdings. These exist from the first day, before
  the portfolio has much history of its own.

VaR (value at risk) at 95%: the one-day loss exceeded on 5% of days.
CVaR (expected shortfall): the average loss on those worst 5% of days.
"""

from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from src.utils import metrics

TRADING_DAYS = 252
Z_95 = 1.6448536269514722
MIN_DAYS = 20  # fewer realised days than this: realised risk numbers are not shown


def performance(values: List[float]) -> dict:
    if len(values) < 3:
        return {}
    return {"total_return": metrics.total_return(values), "cagr": metrics.cagr(values),
            "volatility": metrics.annualized_volatility(values), "sharpe": metrics.sharpe_ratio(values),
            "sortino": metrics.sortino_ratio(values), "max_drawdown": metrics.max_drawdown(values),
            "calmar": metrics.calmar_ratio(values), "win_rate": metrics.win_rate(values)}


def realised_risk(curve: List[dict], benchmark: Optional[pd.Series]) -> dict:
    """VaR, CVaR, beta and series from the portfolio's own equity curve."""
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
    return result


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
