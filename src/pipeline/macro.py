"""
Macro and market-stress data from FRED (Federal Reserve Bank of St. Louis).

Four daily series, all free and keyless through FRED's CSV endpoint:

    DGS10   10-year Treasury yield (%)
    DGS2    2-year Treasury yield (%)
    DTB3    3-month Treasury bill rate (%)
    VIXCLS  CBOE VIX close

They give the agent information that prices alone do not: the level and
slope of interest rates and the market's own estimate of near-term
volatility. DTB3 also serves as the risk-free rate that idle cash earns
under the realistic cost profile.

Timing is the part that matters. A value dated d is treated as known only
from the next trading day, and the environment's observation already ends
the day before the return it is paid on. Together, an agent deciding at
the close of day t-1 sees macro data dated t-2 or earlier. That is
conservative: most of these values are published on the same day.
"""

import io
import os
import time
import urllib.request

import numpy as np
import pandas as pd

FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}&cosd={start}&coed={end}"
FRED_SERIES = {
    "DGS10": "10-year Treasury yield (%)",
    "DGS2": "2-year Treasury yield (%)",
    "DTB3": "3-month Treasury bill rate (%)",
    "VIXCLS": "CBOE VIX close",
}
MACRO_FEATURES = ("vix_log", "vix_change_5d", "term_spread", "rate_10y_change_20d", "tbill_3m")
MAX_FORWARD_FILL_DAYS = 7


class FredSource:
    """Downloads FRED series as CSV, with local caching and retries."""

    def __init__(self, cache_dir=os.path.join("data", "raw", "alternative"), retries=3, timeout=30):
        self.cache_dir = cache_dir
        self.retries = retries
        self.timeout = timeout

    def fetch(self, series_id: str, start: str, end: str) -> pd.Series:
        """One series as a float Series indexed by observation date.

        Missing values (FRED writes them as '.' or blank) become NaN. The
        result is checked for duplicate or unsorted dates.
        """
        os.makedirs(self.cache_dir, exist_ok=True)
        path = os.path.join(self.cache_dir, f"fred_{series_id}_{start}_{end}.csv")
        if os.path.exists(path):
            text = open(path, encoding="utf-8").read()
        else:
            text = self._download(series_id, start, end)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
        return parse_fred_csv(text, series_id)

    def _download(self, series_id, start, end) -> str:
        url = FRED_URL.format(series=series_id, start=start, end=end)
        last_error = None
        for attempt in range(self.retries):
            try:
                with urllib.request.urlopen(url, timeout=self.timeout) as response:
                    return response.read().decode("utf-8")
            except OSError as error:  # network errors, HTTP errors, timeouts
                last_error = error
                time.sleep(2 ** attempt)
        raise RuntimeError(f"Could not download FRED series {series_id}: {last_error}")


def parse_fred_csv(text: str, series_id: str) -> pd.Series:
    """Parse FRED's two-column CSV into a validated float Series."""
    frame = pd.read_csv(io.StringIO(text))
    if list(frame.columns) != ["observation_date", series_id]:
        raise ValueError(f"Unexpected columns for {series_id}: {list(frame.columns)}")
    dates = pd.to_datetime(frame["observation_date"])
    values = pd.to_numeric(frame[series_id], errors="coerce")
    series = pd.Series(values.to_numpy(), index=dates, name=series_id)
    if series.index.has_duplicates:
        raise ValueError(f"{series_id} has duplicate dates")
    if not series.index.is_monotonic_increasing:
        raise ValueError(f"{series_id} dates are not sorted")
    if series.notna().sum() == 0:
        raise ValueError(f"{series_id} has no values")
    return series


def fetch_macro(start: str, end: str, source: FredSource = None) -> pd.DataFrame:
    """All FRED_SERIES as one frame indexed by observation date."""
    source = source or FredSource()
    return pd.concat([source.fetch(s, start, end) for s in FRED_SERIES], axis=1)


def align_to_trading_days(macro: pd.DataFrame, trading_dates) -> pd.DataFrame:
    """Macro values as known on each trading day, with a one-day lag.

    Row d holds, for each series, the latest non-missing observation dated
    on or before the previous trading day (for the first row: the day
    before), carried forward at most MAX_FORWARD_FILL_DAYS calendar days
    over holidays and missing prints. Older gaps stay NaN.
    """
    dates = pd.DatetimeIndex(pd.to_datetime(trading_dates))
    if not dates.is_monotonic_increasing or dates.has_duplicates:
        raise ValueError("trading_dates must be sorted and unique")
    known_by = dates.to_series().shift(1)
    known_by.iloc[0] = dates[0] - pd.Timedelta(days=1)
    left = pd.DataFrame({"known_by": known_by.to_numpy()})

    out = pd.DataFrame(index=dates)
    for column in macro.columns:
        observed = macro[column].dropna()
        right = pd.DataFrame({"obs_date": observed.index, "value": observed.to_numpy()})
        merged = pd.merge_asof(left, right, left_on="known_by", right_on="obs_date",
                               direction="backward",
                               tolerance=pd.Timedelta(days=MAX_FORWARD_FILL_DAYS))
        out[column] = merged["value"].to_numpy()
    return out


def macro_features(macro: pd.DataFrame) -> pd.DataFrame:
    """Features on FRED's own observation dates, from past values only.

    Short gaps (holidays, missing prints) are carried forward a few
    observations before the changes are taken, so a single missing day
    does not erase a 20-day change. Align the result to trading days with
    align_to_trading_days(), which adds the one-day publication lag.
    """
    filled = macro.ffill(limit=5)
    vix_log = np.log(filled["VIXCLS"])
    return pd.DataFrame({
        "vix_log": vix_log,
        "vix_change_5d": vix_log - vix_log.shift(5),
        "term_spread": filled["DGS10"] - filled["DGS2"],
        "rate_10y_change_20d": filled["DGS10"] - filled["DGS10"].shift(20),
        "tbill_3m": filled["DTB3"],
    }, index=macro.index)


def build_macro_inputs(trading_dates, start: str, end: str, source: FredSource = None):
    """Lag-aligned macro features and the risk-free rate for trading_dates.

    Downloads from one year before `start`, so 5- and 20-day changes are
    already defined on the first trading day.

    Returns:
        (features, rf_annual): a DataFrame of MACRO_FEATURES and a Series
        of annual risk-free rates (fractions), both indexed by trading date.
    """
    fetch_start = (pd.Timestamp(start) - pd.DateOffset(years=1)).strftime("%Y-%m-%d")
    macro = fetch_macro(fetch_start, end, source)
    features = align_to_trading_days(macro_features(macro), trading_dates)
    rf = align_to_trading_days(macro[["DTB3"]], trading_dates)["DTB3"] / 100.0
    return features[list(MACRO_FEATURES)], rf.rename("rf_annual")
