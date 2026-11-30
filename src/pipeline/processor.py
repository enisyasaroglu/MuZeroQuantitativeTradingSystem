import json
import os
import time
import contextlib
import io
import numpy as np
import pandas as pd
from stockstats import StockDataFrame as Sdf
from rich.console import Console
from rich.table import Table
from rich import box


from configs.base_config import config

console = Console()


class DataProcessor:
    """Handles feature engineering, chronological splitting, and normalization.

    Pipeline order: clean -> log returns -> split (with embargo) ->
    technical indicators (per split) -> normalize (train stats only) ->
    drop raw OHLC. See individual methods for why each step is ordered
    this way -- the ordering is what prevents look-ahead bias.
    """

    # Indicators that stockstats measures in PRICE units. As the index
    # rises (e.g. ~2,000 -> ~4,800) their raw values drift upward, so
    # z-scoring them with train-only statistics pushes later splits many
    # standard deviations outside the training range. Dividing by the
    # closing price makes them scale-free.
    PRICE_SCALED = ("macd", "atr_30", "boll_ub", "boll_lb")

    # Columns that are identifiers, raw prices or the raw return used for
    # P&L. Every other column is a feature and is z-scored with training
    # statistics.
    NOT_NORMALISED = ("date", "tic", "log_return", "log_return_norm",
                      "open", "high", "low", "close", "day")

    def __init__(self):
        self.tech_indicators = config.TECH_INDICATORS
        # Filled by normalize(): the training-split mean and standard
        # deviation of every normalised column, so a saved model can be
        # paired with the exact scaling its inputs were built with.
        self.normalisation_stats = {}

    def clean_data(self, df):
        df = df.copy().dropna()
        subset_col = ['date', 'tic'] if 'tic' in df.columns else ['date']
        df = df.drop_duplicates(subset=subset_col, keep='last')
        return df.sort_values(by='date').reset_index(drop=True)

    def add_log_returns(self, df):
        df = df.copy()
        df['log_return'] = np.log(df['close'] / df['close'].shift(1))
        return df.dropna(subset=['log_return']).reset_index(drop=True)

    def split_data(self, df):
        """Chronological three-way split with an embargo gap of
        config.EMBARGO_DAYS rows between adjacent splits. The gap is added
        on top of each split's configured share, not taken out of it."""
        n = len(df)
        embargo = config.EMBARGO_DAYS
        train_end = int(n * config.TRAIN_SPLIT)
        val_end = train_end + embargo + int(n * config.VAL_SPLIT)

        train_df = df.iloc[:train_end].copy()
        val_df = df.iloc[train_end + embargo: val_end].copy()
        test_df = df.iloc[val_end + embargo:].copy()

        return train_df.reset_index(drop=True), val_df.reset_index(drop=True), test_df.reset_index(drop=True)

    def add_technical_indicators(self, df):
        """Adds the configured stockstats indicators.

        No try/except around the indicator lookup on purpose: a typo in
        config.TECH_INDICATORS must raise, not silently shrink the
        observation vector.

        Price-unit indicators (see PRICE_SCALED) are divided by `close`,
        so `close` must still be present in df when this runs. It is
        dropped later, in normalize() via _drop_raw_ohlc().
        """
        if df.empty:
            return df
        df = df.copy()
        stock = Sdf.retype(df.copy())

        for indicator in self.tech_indicators:
            df[indicator] = stock[indicator].values

        for col in self.PRICE_SCALED:
            if col in df.columns:
                df[col] = df[col] / df['close']

        return df.dropna().reset_index(drop=True)

    def normalize(self, train_df, val_df, test_df):
        """Z-Score normalisation using TRAINING SET statistics only.

        log_return is deliberately EXCLUDED from cols_to_norm and left
        raw -- trading_env.py's portfolio compounding
        (portfolio_value *= exp(net_return)) needs the true economic
        return, not a z-scored value; np.exp() of a z-score (typically
        in the range ±2 to ±4) rather than a real daily return
        (typically ±0.01-0.05) would produce a multi-x portfolio swing
        from a single step. log_return_norm is added as a SEPARATE
        column for the observation instead, mirroring the pattern
        already documented in trading_env.py's own docstring.
        """
        cols_to_norm = [c for c in train_df.columns if c not in self.NOT_NORMALISED]

        train_mean = train_df[cols_to_norm].mean()
        train_std = train_df[cols_to_norm].std()
        return_mean = float(train_df['log_return'].mean()) if 'log_return' in train_df.columns else 0.0
        return_std = float(train_df['log_return'].std()) if 'log_return' in train_df.columns else 1.0

        self.normalisation_stats = {
            "fitted_on": "train",
            "train_start": str(train_df['date'].iloc[0]) if 'date' in train_df.columns and len(train_df) else None,
            "train_end": str(train_df['date'].iloc[-1]) if 'date' in train_df.columns and len(train_df) else None,
            "epsilon": 1e-8,
            "mean": {**{c: float(train_mean[c]) for c in cols_to_norm}, "log_return": return_mean},
            "std": {**{c: float(train_std[c]) for c in cols_to_norm}, "log_return": return_std},
        }

        train_df = train_df.copy()
        val_df = val_df.copy()
        test_df = test_df.copy()

        for df in (train_df, val_df, test_df):
            if not df.empty and 'log_return' in df.columns:
                df['log_return_norm'] = (df['log_return'] - return_mean) / (return_std + 1e-8)

        train_df[cols_to_norm] = (train_df[cols_to_norm] - train_mean) / (train_std + 1e-8)
        if not val_df.empty:
            val_df[cols_to_norm] = (val_df[cols_to_norm] - train_mean) / (train_std + 1e-8)
        if not test_df.empty:
            test_df[cols_to_norm] = (test_df[cols_to_norm] - train_mean) / (train_std + 1e-8)

        return self._drop_raw_ohlc(train_df), self._drop_raw_ohlc(val_df), self._drop_raw_ohlc(test_df)

    @staticmethod
    def _drop_raw_ohlc(df):
        """Drops raw price-scale columns before the frame reaches
        trading_env.py. open/high/low/close are SPY-scale values (hundreds),
        and `day` is FinRL's integer weekday column -- either would enter
        the observation unnormalised, alongside Z-scored indicators
        (~N(0,1) scale) and log_return_norm, if left in."""
        cols_to_drop = [c for c in ['open', 'high', 'low', 'close', 'day'] if c in df.columns]
        return df.drop(columns=cols_to_drop)

    def process(self, raw_df):
        with console.status("[bold green]Calculating indicators and applying the embargo...[/bold green]",
                            spinner="dots"):
            df_clean = self.clean_data(raw_df)
            df_returns = self.add_log_returns(df_clean)

            train_raw, val_raw, test_raw = self.split_data(df_returns)

            train_feat = self.add_technical_indicators(train_raw)
            val_feat = self.add_technical_indicators(val_raw)
            test_feat = self.add_technical_indicators(test_raw)

            return self.normalize(train_feat, val_feat, test_feat)

    def process_extended(self, raw_df, macro_source=None):
        """Base features plus macro data and market-regime probabilities.

        Adds, for every day:
          * the five MACRO_FEATURES from FRED (src/pipeline/macro.py), as
            known the previous trading day;
          * p_bear, p_sideways, p_bull: forward-filtered probabilities from
            a 3-state HMM fitted on the training split's returns only
            (src/regime/regime_detector.py).

        Both use past data only (see the leakage tests), so they are
        computed on the full series and then cut at the same split
        boundaries as the base features. Rows where any of them is not
        yet defined (the first weeks of 2010) are dropped.
        """
        from src.pipeline.macro import build_macro_inputs
        from src.regime.regime_detector import RegimeDetector

        df = self.add_log_returns(self.clean_data(raw_df))
        dates = pd.to_datetime(df["date"])
        macro, _ = build_macro_inputs(dates, config.START_DATE, config.END_DATE, macro_source)

        train_raw, val_raw, test_raw = self.split_data(df)
        detector = RegimeDetector().fit(train_raw["log_return"])
        regimes = detector.filtered_probabilities(df["log_return"])
        regimes.index = dates.loc[regimes.index]

        extras = macro.join(regimes, how="left")
        extras.index.name = "date"

        parts = []
        for split in (train_raw, val_raw, test_raw):
            feat = self.add_technical_indicators(split)
            feat = feat.merge(extras, left_on=pd.to_datetime(feat["date"]), right_index=True, how="left")
            feat = feat.drop(columns=["key_0"], errors="ignore")
            parts.append(feat.dropna().reset_index(drop=True))
        return self.normalize(*parts)

    def process_multi_asset(self, raw_df):
        """
        Multi-asset pipeline. Structurally reuses process()'s per-asset
        logic (clean -> log returns -> split -> indicators -> normalize)
        rather than reimplementing it, so a future fix to the single-asset
        path (e.g. the embargo-gap fix in split_data(), or the
        log_return_norm fix in normalize()) can't silently diverge between
        the two paths again.

        Two things a naive multi-asset extension would get wrong, both
        handled explicitly:
          1. Log returns must be computed WITHIN each ticker's own series,
             not across interleaved multi-ticker rows -- a groupby-free
             shift(1) on a long-format frame would take the previous
             ROW's close, which is a different ticker's price at ticker
             boundaries.
          2. Every ticker must end up with an IDENTICAL set of
             post-processing dates, or MultiAssetTradingEnv's df.pivot()
             produces NaN for any (date, ticker) gap. Restricting to the
             date INTERSECTION across all tickers before splitting
             guarantees this by construction; the final loop below then
             checks that guarantee held, rather than assuming it.

        Normalisation is computed PER TICKER (each asset's own train-split
        mean/std), not pooled across assets -- an indicator's or return's
        scale can differ meaningfully between assets with very different
        price/volatility profiles (e.g. GLD vs QQQ), so a pooled mean/std
        would distort the less-volatile asset's Z-scores toward the
        more-volatile asset's scale.
        """
        if 'tic' not in raw_df.columns:
            raise ValueError("process_multi_asset requires a 'tic' column identifying each asset.")

        tickers = sorted(raw_df['tic'].unique())

        # Step 1: clean + log returns, PER TICKER (see docstring point 1).
        per_ticker = {}
        for tic in tickers:
            df_t = raw_df[raw_df['tic'] == tic]
            df_t = self.clean_data(df_t)
            df_t = self.add_log_returns(df_t)
            per_ticker[tic] = df_t

        # Step 2: restrict every ticker to the date INTERSECTION across all
        # tickers (see docstring point 2), before splitting.
        common_dates = set(per_ticker[tickers[0]]['date'])
        for tic in tickers[1:]:
            common_dates &= set(per_ticker[tic]['date'])
        if not common_dates:
            raise ValueError(f"No overlapping dates across tickers {tickers} after cleaning.")

        for tic in tickers:
            df_t = per_ticker[tic]
            per_ticker[tic] = df_t[df_t['date'].isin(common_dates)].sort_values('date').reset_index(drop=True)

        # Step 3: split, indicators, normalize -- PER TICKER, reusing the
        # exact same methods the single-asset path uses. Because every
        # ticker was already restricted to identical dates in step 2, and
        # split_data()'s split is purely positional, every ticker's
        # train/val/test boundaries land on the same actual dates.
        train_parts, val_parts, test_parts = [], [], []
        stats_by_ticker = {}
        for tic in tickers:
            train_raw, val_raw, test_raw = self.split_data(per_ticker[tic])

            train_feat = self.add_technical_indicators(train_raw)
            val_feat = self.add_technical_indicators(val_raw)
            test_feat = self.add_technical_indicators(test_raw)

            train_norm, val_norm, test_norm = self.normalize(train_feat, val_feat, test_feat)
            stats_by_ticker[tic] = self.normalisation_stats

            train_parts.append(train_norm)
            val_parts.append(val_norm)
            test_parts.append(test_norm)

        self.normalisation_stats = {"per_ticker": stats_by_ticker}

        train_df = pd.concat(train_parts, ignore_index=True).sort_values(['date', 'tic']).reset_index(drop=True)
        val_df = pd.concat(val_parts, ignore_index=True).sort_values(['date', 'tic']).reset_index(drop=True)
        test_df = pd.concat(test_parts, ignore_index=True).sort_values(['date', 'tic']).reset_index(drop=True)

        # Explicit guarantee, not an assumption: confirm every ticker's
        # per-split indicator computation actually preserved identical
        # date coverage (should hold by construction given step 2, but
        # checked directly here rather than left implicit -- this is what
        # multi_asset_env.py's own NaN assert would otherwise be silently
        # relying on without this check existing anywhere).
        for name, split_df in [("train", train_df), ("val", val_df), ("test", test_df)]:
            if split_df.empty:
                continue
            counts = split_df.groupby('tic')['date'].nunique()
            if counts.nunique() > 1:
                raise ValueError(
                    f"process_multi_asset: '{name}' split has unequal date "
                    f"coverage per ticker after indicator computation: {counts.to_dict()}"
                )

        return train_df, val_df, test_df


def build_dataset(name: str) -> dict:
    """Download (or reuse cached) data, build one dataset and save it.

    Returns a summary with the row count and date range of each split.
    """
    from src.pipeline.data_fetcher import DataFetcher
    from src.pipeline.datasets import SPLITS, dataset_dir

    fetcher = DataFetcher()
    processor = DataProcessor()
    quiet = (contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()))

    if name == "multi_asset":
        with quiet[0], quiet[1]:
            raw_df, _ = fetcher.fetch_universe(verbose=False)
        splits = processor.process_multi_asset(raw_df)
    else:
        with quiet[0], quiet[1]:
            raw_df = fetcher.fetch_data([config.TICKER], config.START_DATE, config.END_DATE, verbose=False)
        if raw_df is None:
            raise RuntimeError(f"No price data for {config.TICKER}; check the network or the cache.")
        splits = processor.process_extended(raw_df) if name == "extended" else processor.process(raw_df)

    out_dir = dataset_dir(name)
    os.makedirs(out_dir, exist_ok=True)
    summary = {}
    for split_name, frame in zip(SPLITS, splits):
        frame.to_csv(os.path.join(out_dir, f"{split_name}_data.csv"), index=False)
        dates = pd.to_datetime(frame["date"])
        summary[split_name] = {"rows": len(frame), "start": f"{dates.min():%Y-%m-%d}",
                               "end": f"{dates.max():%Y-%m-%d}"}
    with open(os.path.join(out_dir, "normalisation_stats.json"), "w", encoding="utf-8") as handle:
        json.dump(processor.normalisation_stats, handle, indent=4)
    return summary


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Build processed train/val/test datasets.")
    parser.add_argument("--dataset", default="base", choices=["base", "extended", "multi_asset", "all"])
    args = parser.parse_args()

    names = ["base", "extended", "multi_asset"] if args.dataset == "all" else [args.dataset]
    for name in names:
        start_time = time.time()
        summary = build_dataset(name)
        table = Table(title=f"Dataset: {name}", box=box.ROUNDED, header_style="bold green")
        for column in ("Split", "Rows", "Start", "End"):
            table.add_column(column)
        for split_name, info in summary.items():
            table.add_row(split_name, f"{info['rows']:,}", info["start"], info["end"])
        console.print(table)
        console.print(f"Embargo {config.EMBARGO_DAYS} trading days between splits; "
                      f"normalisation fitted on train only; {time.time() - start_time:.1f}s\n")
