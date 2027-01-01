"""
Alternative and macro data for the dashboard, from free official sources.

FRED (Federal Reserve Bank of St. Louis) series grouped by what they say
about markets: rates and the yield curve, credit stress, inflation
expectations, the labour market, sentiment and growth. Each comes with
its latest value, the change since the previous reading, the date it
refers to and two years of history.

Values are published with a delay (daily series a day later, monthly ones
weeks later); the date shown is the date the value refers to.
"""

import glob
import logging
import os
import time
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Callable, List

import pandas as pd

from src.pipeline.macro import FredSource

log = logging.getLogger("trading.alternative")


@dataclass(frozen=True)
class Series:
    id: str
    name: str
    group: str
    unit: str
    why: str
    transform: str = "level"  # or "yoy": percentage change over 12 months


MACRO = [
    Series("DGS10", "10-year Treasury yield", "Rates", "%", "The benchmark long-term interest rate."),
    Series("DGS2", "2-year Treasury yield", "Rates", "%", "Tracks where markets expect policy rates to go."),
    Series("T10Y2Y", "Yield curve (10y minus 2y)", "Rates", "pp",
           "Negative (inverted) curves have preceded most US recessions."),
    Series("DFF", "Fed funds rate", "Rates", "%", "The Federal Reserve's policy rate."),
    Series("BAMLH0A0HYM2", "High-yield credit spread", "Credit", "pp",
           "Extra yield on junk bonds; it widens when investors fear defaults."),
    Series("T5YIE", "5-year breakeven inflation", "Inflation", "%",
           "Inflation the bond market expects over the next five years."),
    Series("CPIAUCSL", "CPI inflation", "Inflation", "% y/y", "Consumer prices over the last 12 months.", "yoy"),
    Series("UNRATE", "Unemployment rate", "Labour", "%", "Share of the labour force without a job."),
    Series("ICSA", "Initial jobless claims", "Labour", "thousands",
           "Weekly new unemployment claims: an early sign of layoffs."),
    Series("UMCSENT", "Consumer sentiment", "Sentiment", "index", "University of Michigan survey of households."),
    Series("A191RL1Q225SBEA", "Real GDP growth", "Growth", "% ann.", "Quarterly growth of the economy, annualised."),
    Series("DCOILWTICO", "WTI crude oil", "Commodities", "$/bbl", "Energy prices feed inflation and margins."),
]


def _prepare(series: Series, raw: pd.Series) -> pd.Series:
    values = raw.dropna()
    if series.transform == "yoy":
        values = (values / values.shift(12) - 1.0).dropna() * 100
    if series.id == "ICSA":
        values = values / 1000.0
    return values


def macro_snapshot(fetch: Callable[[str, str, str], pd.Series], today: date) -> List[dict]:
    """Latest reading, change and two-year history of every MACRO series."""
    start = (today - timedelta(days=365 * 3)).isoformat()
    rows = []
    for series in MACRO:
        try:
            values = _prepare(series, fetch(series.id, start, today.isoformat()))
        except Exception as exc:  # one failing series must not hide the others
            rows.append({"id": series.id, "name": series.name, "group": series.group, "unit": series.unit,
                         "why": series.why, "error": f"{type(exc).__name__}: {exc}"})
            continue
        if values.empty:
            rows.append({"id": series.id, "name": series.name, "group": series.group, "unit": series.unit,
                         "why": series.why, "error": "no data for the period"})
            continue
        recent = values[values.index >= pd.Timestamp(today - timedelta(days=730))]
        step = max(1, len(recent) // 120)
        rows.append({
            "id": series.id, "name": series.name, "group": series.group, "unit": series.unit, "why": series.why,
            "value": float(values.iloc[-1]), "date": values.index[-1].date().isoformat(),
            "previous": float(values.iloc[-2]) if len(values) > 1 else None,
            "change": float(values.iloc[-1] - values.iloc[-2]) if len(values) > 1 else None,
            "history": [{"date": d.date().isoformat(), "value": float(v)} for d, v in recent.iloc[::step].items()],
            "source": "FRED",
        })
    return rows


RETRY_SECONDS = 600
SAVED_DAYS = 10


def fred_fetcher(cache_dir: str = "data/raw/alternative") -> Callable[[str, str, str], pd.Series]:
    """Downloads FRED series, each request once (then from its saved file). When FRED refuses,
    the newest saved file of the series that covers the period is used, if it ends at most
    SAVED_DAYS before it, and FRED is left alone for RETRY_SECONDS instead of being asked
    again for every portfolio."""
    source = FredSource(cache_dir=cache_dir, retries=1, timeout=8)  # pages wait for this: one quick try
    refused = {}  # "last": when FRED last refused, and the error

    def fetch(series: str, start: str, end: str) -> pd.Series:
        at, error = refused.get("last", (None, None))
        saved = os.path.exists(os.path.join(cache_dir, f"fred_{series}_{start}_{end}.csv"))
        if saved or at is None or time.monotonic() - at > RETRY_SECONDS:
            try:
                found = source.fetch(series, start, end)
                if not saved:
                    refused.clear()
                return found
            except RuntimeError as exc:
                refused["last"], error = (time.monotonic(), exc), exc
        files = [os.path.basename(p)[:-4].split("_")[-2:] for p in
                 glob.glob(os.path.join(cache_dir, f"fred_{series}_*_*.csv"))]
        oldest_end = (date.fromisoformat(end) - timedelta(days=SAVED_DAYS)).isoformat()
        covering = [(until, since) for since, until in files if since <= start and until >= oldest_end]
        if not covering:
            raise error
        until, since = max(covering)
        log.warning("FRED refused %s; using the saved file to %s", series, until)
        return source.fetch(series, since, until).loc[start:end]

    return fetch
