"""
Valuation agent, first version: is a stock cheap or expensive, and why.

For each stock, on the assessment date:

1. Valuation yields, all "higher = cheaper":
     earnings yield   TTM net income / market value        (inverse of P/E)
     EBIT / EV        TTM operating income / enterprise value
     FCF yield        TTM (operating cash flow - capex) / market value
     sales / EV       TTM revenue / enterprise value
     book yield       equity / market value (financials only, where book value means something)
   Banks, insurers and brokers (sector Financials) use earnings and book
   yield, plus EBIT / EV where operating income is reported (Visa, Mastercard).
2. Each yield is compared with the stock's own month-end history over the
   last ten years, and with its sector peers today, as percentiles: 80 means
   cheaper than 80% of those readings.
3. Value score = the average of those percentiles. 70 or more is "cheap",
   30 or less "expensive", between is "fair". Fewer than two usable yields,
   or losses on both earnings and free cash flow: "can't assess".
4. Quality, growth and price trend don't change the score; they become
   reasons and warnings (a cheap stock with falling sales and a falling price
   may be a value trap).

Market value uses shares on today's split basis (Yahoo's closes are
split-adjusted, so shares reported before a split are scaled by it).
Rules only, no fitted model: every verdict can be traced to its numbers.
This is research output, not investment advice.
"""

from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Dict, List, Optional

import logging

import numpy as np
import pandas as pd

from src.service.fundamentals import Facts

log = logging.getLogger("trading.valuation")
MODEL_VERSION = "valuation-v1.1"  # v1.1: 565-stock universe (wider peer groups), foreign filers named
TAX_RATE = 0.21
HISTORY_YEARS = 10
MIN_HISTORY = 36        # month-ends of own history needed for that comparison
MIN_PEERS = 4
CHEAP, EXPENSIVE = 70.0, 30.0

YIELDS = {
    "earnings_yield": "Earnings yield",
    "ebit_ev": "EBIT / enterprise value",
    "fcf_yield": "Free-cash-flow yield",
    "sales_ev": "Sales / enterprise value",
    "book_yield": "Book yield",
}
FINANCIALS = "Financials"


@dataclass
class Assessment:
    ticker: str
    sector: str
    as_of: str
    verdict: str                  # cheap, fair, expensive, cant_assess
    value_score: Optional[float]  # 0-100, higher = cheaper
    confidence: str               # high, medium, low
    price: float
    metrics: Dict[str, Optional[float]]
    percentiles: Dict[str, Dict[str, Optional[float]]]  # yield -> {own, sector, combined}
    reasons: List[dict] = field(default_factory=list)   # {kind, text, strength}
    model_version: str = MODEL_VERSION

    def to_dict(self) -> dict:
        return asdict(self)


def split_factor(splits: Optional[pd.Series], since: date) -> float:
    """How many of today's shares one share counted on `since` has become."""
    if splits is None:
        return 1.0
    after = splits[(splits.index > pd.Timestamp(since)) & (splits > 0)]
    return float(np.prod(after.values)) if len(after) else 1.0


def yields_on(facts: Facts, on: date, close: float, splits: Optional[pd.Series], financial: bool) -> Dict:
    """The valuation yields and the inputs behind them, as known on `on` at price `close`."""
    counted = facts.shares(on)
    if counted is None or not close or close <= 0:
        return {}
    shares, counted_on = counted
    market_value = shares * split_factor(splits, counted_on) * close
    if market_value <= 0:  # a zero or negative share count in the filing
        return {}
    revenue, income = facts.flow("revenue", on), facts.flow("net_income", on)
    ebit, cfo, capex = facts.flow("operating_income", on), facts.flow("cfo", on), facts.flow("capex", on)
    equity = facts.instant("equity", on)
    cash = (facts.instant("cash", on) or 0.0) + (facts.instant("short_investments", on) or 0.0)
    debt = facts.debt(on)
    ev = market_value + debt - cash
    out = {"market_value": market_value, "enterprise_value": ev, "revenue": revenue, "net_income": income,
           "operating_income": ebit, "free_cash_flow": None if cfo is None else cfo - (capex or 0.0),
           "debt": debt, "cash": cash, "equity": equity}
    out["earnings_yield"] = None if income is None else income / market_value
    out["ebit_ev"] = None if ebit is None or ev <= 0 else ebit / ev
    if financial:
        out["book_yield"] = None if not equity or equity <= 0 else equity / market_value
    else:
        out["fcf_yield"] = None if out["free_cash_flow"] is None else out["free_cash_flow"] / market_value
        out["sales_ev"] = None if revenue is None or ev <= 0 else revenue / ev
    return out


def percentile(value: float, sample: List[float]) -> float:
    """Share of `sample` at or below `value`, 0-100."""
    return 100.0 * sum(1 for x in sample if x <= value) / len(sample)


def assess_all(facts: Dict[str, Facts], close: pd.DataFrame, adjusted: pd.DataFrame,
               splits: Optional[pd.DataFrame], sectors: Dict[str, str], as_of: date) -> List[Assessment]:
    """Assess every stock in `facts` on `as_of`. `close`: split-adjusted closes; `adjusted`: also
    dividend-adjusted (for momentum); `splits`: split ratios by day (0 = none)."""
    close, adjusted = close.loc[:pd.Timestamp(as_of)], adjusted.loc[:pd.Timestamp(as_of)]
    month_ends = close.groupby(close.index.to_period("M")).tail(1).index
    month_ends = month_ends[(month_ends < pd.Timestamp(as_of) - pd.Timedelta(days=20))
                            & (month_ends >= pd.Timestamp(as_of) - pd.DateOffset(years=HISTORY_YEARS))]
    today, history = {}, {}
    for ticker, f in facts.items():
        if ticker not in close or close[ticker].dropna().empty:
            continue
        financial = sectors.get(ticker) == FINANCIALS
        sp = None if splits is None or ticker not in splits else splits[ticker].fillna(0.0)
        series = close[ticker].dropna()
        today[ticker] = yields_on(f, as_of, float(series.iloc[-1]), sp, financial)
        history[ticker] = [yields_on(f, d.date(), float(series.loc[d]), sp, financial)
                           for d in month_ends if d in series.index]
    found, failed = [], {}
    for t in sorted(t for t in today if today[t]):
        try:
            found.append(_assess(t, sectors, as_of, today, history[t], close[t].dropna(), adjusted[t].dropna()))
        except Exception as exc:  # one company's odd figures must not stop the rest
            today[t], failed[t] = {}, f"{type(exc).__name__}: {exc}"
            log.warning("%s: assessment failed (%s: %s)", t, type(exc).__name__, exc)
    for t in sorted(t for t in today if not today[t]):  # reported, never silently dropped
        if t in failed:
            why = f"its figures could not be processed ({failed[t]})"
        elif facts[t].foreign:
            why = ("it is a foreign company filing annual 20-F or 40-F reports, often under IFRS and in another "
                   "currency, with ADR share ratios; this version covers 10-K and 10-Q filers only")
        elif facts[t].shares(as_of) is None:
            why = "no usable share count in its SEC filings (several share classes, or company-specific labels)"
        else:
            why = "its SEC figures are missing or older than 200 days"
        found.append(Assessment(t, sectors.get(t, ""), as_of.isoformat(), "cant_assess", None, "low",
                                float(close[t].dropna().iloc[-1]), {}, {},
                                [{"kind": "data", "text": f"Can't assess: {why}.", "strength": 1.0}]))
    return sorted(found, key=lambda a: a.ticker)


def score_yields(now: dict, own_history: List[dict], peers: List[dict]):
    """The cheapness score from a stock's yields today, its own past yields and its sector peers' yields
    today. Returns (percentiles, score); score is None, with the reason, when it can't be ranked.
    Shared by the live agent and the historical test, so both score exactly alike."""
    pct: Dict[str, Dict[str, Optional[float]]] = {}
    for name in [k for k in YIELDS if k in now]:
        value = now.get(name)
        if value is None:
            continue
        own = [h[name] for h in own_history if h.get(name) is not None]
        group = [p[name] for p in peers if p.get(name) is not None]
        own_p = percentile(value, own) if len(own) >= MIN_HISTORY else None
        peer_p = percentile(value, group) if len(group) >= MIN_PEERS else None
        known = [p for p in (own_p, peer_p) if p is not None]
        pct[name] = {"own": own_p, "sector": peer_p, "combined": float(np.mean(known)) if known else None,
                     "history_months": len(own), "peers": len(group)}
    scored = [v["combined"] for v in pct.values() if v["combined"] is not None]
    losing = (now.get("earnings_yield") or 0) < 0 and (now.get("fcf_yield") or now.get("book_yield") or 0) <= 0
    if losing:
        return pct, None, "losses on both earnings and cash flow: yields can't rank it"
    if len(scored) < 2:
        return pct, None, "fewer than two usable valuation measures"
    return pct, float(np.mean(scored)), None


def _assess(ticker, sectors, as_of, today, own_history, close, adjusted) -> Assessment:
    now, sector = today[ticker], sectors.get(ticker, "")
    peers = [today[t] for t in today if t != ticker and today[t] and sectors.get(t) == sector]
    pct, score, why = score_yields(now, own_history, peers)
    scored = {k: v["combined"] for k, v in pct.items() if v["combined"] is not None}
    price = float(close.iloc[-1])
    metrics = {**{k: now.get(k) for k in YIELDS if k in now}, **_quality(now), **_trend(close, adjusted)}
    metrics.update({k: now.get(k) for k in ("market_value", "enterprise_value", "revenue", "net_income",
                                            "operating_income", "free_cash_flow", "debt", "cash", "equity")})
    if score is None:
        return Assessment(ticker, sector, as_of.isoformat(), "cant_assess", None, "low", price, metrics, pct,
                          [{"kind": "data", "text": f"Can't assess: {why}.", "strength": 1.0}])
    verdict = "cheap" if score >= CHEAP else "expensive" if score <= EXPENSIVE else "fair"
    spread = float(np.std(list(scored.values())))
    deep = sum(1 for v in pct.values() if (v["history_months"] or 0) >= 60)
    confidence = "high" if len(scored) >= 3 and spread < 20 and deep >= 2 else \
        "low" if len(scored) < 3 or spread > 30 else "medium"
    reasons = _valuation_reasons(now, pct, sector) + _other_reasons(verdict, metrics)
    reasons.sort(key=lambda r: -r["strength"])
    return Assessment(ticker, sector, as_of.isoformat(), verdict, round(score, 1), confidence, price, metrics,
                      pct, reasons)


def _quality(now: dict) -> dict:
    ebit, revenue = now.get("operating_income"), now.get("revenue")
    invested = (now.get("debt") or 0) + (now.get("equity") or 0) - (now.get("cash") or 0)
    net_debt = (now.get("debt") or 0) - (now.get("cash") or 0)
    return {"return_on_capital": None if ebit is None or invested <= 0 else ebit * (1 - TAX_RATE) / invested,
            "operating_margin": None if ebit is None or not revenue else ebit / revenue,
            "net_debt_to_ebit": None if ebit is None or ebit <= 0 else net_debt / ebit}


def _trend(close: pd.Series, adjusted: pd.Series) -> dict:
    out = {"momentum_12_1": None, "from_52w_high": None, "volatility": None}
    if len(adjusted) > 252:
        out["momentum_12_1"] = float(adjusted.iloc[-22] / adjusted.iloc[-253] - 1)
        out["volatility"] = float(adjusted.pct_change().iloc[-252:].std() * np.sqrt(252))
        out["from_52w_high"] = float(close.iloc[-1] / close.iloc[-252:].max() - 1)
    return out


def _fmt(name: str, value: float) -> str:
    return f"{value:.2f}x" if name == "sales_ev" else f"{value:.1%}"


def _valuation_reasons(now: dict, pct: dict, sector: str) -> List[dict]:
    reasons = []
    for name, p in pct.items():
        if p["combined"] is None:
            continue
        parts = []
        if p["own"] is not None:
            parts.append(f"cheaper than {p['own']:.0f}% of its own month-ends over the last "
                         f"{min(HISTORY_YEARS, p['history_months'] // 12)} years")
        if p["sector"] is not None:
            parts.append(f"cheaper than {p['sector']:.0f}% of {p['peers']} {sector} peers")
        lean = "cheap" if p["combined"] >= 60 else "expensive" if p["combined"] <= 40 else "neutral"
        reasons.append({"kind": f"valuation_{lean}", "strength": abs(p["combined"] - 50) / 50,
                        "text": f"{YIELDS[name]} {_fmt(name, now[name])}: {' and '.join(parts)}."})
    return reasons


def _other_reasons(verdict: str, m: dict) -> List[dict]:
    out = []
    roc, margin, leverage = m.get("return_on_capital"), m.get("operating_margin"), m.get("net_debt_to_ebit")
    mom, high = m.get("momentum_12_1"), m.get("from_52w_high")
    if roc is not None and roc >= 0.15:
        out.append({"kind": "quality_good", "strength": 0.5,
                    "text": f"High return on capital, {roc:.0%} after tax: a quality business."})
    elif roc is not None and roc < 0.05:
        out.append({"kind": "quality_weak", "strength": 0.5,
                    "text": f"Low return on capital, {roc:.0%} after tax: cheapness may be deserved."})
    if leverage is not None and leverage > 3:
        out.append({"kind": "risk", "strength": 0.6,
                    "text": f"Heavy debt: net debt is {leverage:.1f}x operating profit."})
    if margin is not None and margin < 0:
        out.append({"kind": "risk", "strength": 0.6, "text": f"Operating loss: margin {margin:.0%}."})
    if mom is not None:
        if verdict == "cheap" and mom < -0.10:
            out.append({"kind": "risk", "strength": 0.7,
                        "text": f"Possible value trap: the price fell {mom:.0%} over the past year (excluding "
                                f"the last month), so the market may know something the numbers don't yet."})
        elif verdict == "expensive" and mom > 0.20:
            out.append({"kind": "context", "strength": 0.5,
                        "text": f"Expensive but in favour: up {mom:.0%} over the past year. Expensive stocks "
                                f"can stay expensive while momentum lasts."})
        elif high is not None and high < -0.30:
            out.append({"kind": "context", "strength": 0.4,
                        "text": f"{-high:.0%} below its 52-week high."})
    return out


def fetch_facts(edgar, instruments, log=print, attempts: int = 3, wait: float = 2.0) -> Dict[str, Facts]:
    """Each stock's SEC figures; a stock SEC doesn't know, or whose file still fails after
    `attempts` tries (a dropped connection is common on large files), is logged and skipped."""
    import time

    ciks = edgar.ciks()
    facts = {}
    for t in [i.ticker for i in instruments]:
        cik = ciks.get(t.upper()) or ciks.get(t.replace("-", ".").upper())
        if cik is None:
            log(f"{t}: not found in SEC's company list, skipped")
            continue
        for attempt in range(1, attempts + 1):
            try:
                facts[t] = edgar.facts(cik)
                break
            except Exception as exc:  # one company's bad file must not stop the rest
                if attempt == attempts:
                    log(f"{t}: EDGAR download failed {attempts} times ({type(exc).__name__}: {exc}), skipped")
                else:
                    time.sleep(wait * attempt)
    return facts


def refresh(store, edgar, market_data, as_of: date, instruments, log=print) -> List[Assessment]:
    """Assess `instruments` (universe.Instrument stocks) on `as_of` and add the verdicts to the ledger.

    Prices are downloaded fresh (not from the cache) because market value needs Yahoo's stock
    split history, which the cache doesn't keep."""
    from datetime import timedelta

    facts = fetch_facts(edgar, instruments, log)
    start = as_of - timedelta(days=int(365.25 * (HISTORY_YEARS + 1.5)))
    prices = market_data.history(sorted(facts), start, as_of)
    as_of = min(as_of, prices.close.dropna(how="all").index[-1].date())
    found = assess_all(facts, prices.close, prices.adjusted, prices.splits,
                       {i.ticker: i.sector for i in instruments}, as_of)
    added = store.save_assessments([a.to_dict() for a in found])
    log(f"{len(found)} stocks assessed on {as_of}; {added} new verdicts in the ledger")
    return found
