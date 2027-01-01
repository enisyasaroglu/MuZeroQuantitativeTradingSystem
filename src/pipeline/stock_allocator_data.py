"""
Data for the MuZero stock allocator (src/env/stock_allocator_env.py).

Downloads adjusted daily closes for the service's stock universe
(src/service/universe.py) and writes train/val/test files to
data/processed/stock_allocator/. Each file holds its split's days plus
WARM_UP earlier days marked in_split = 0, which feed the ranker and the
features but are never traded. normalisation_stats.json holds the
training split's feature means and standard deviations.

Splits by decision date (fixed before any training):
    train  2005-01-03 .. 2018-12-31
    val    2019-01-02 .. 2023-10-30
    test   2023-10-31 .. the latest close  (the service's out-of-sample period)

Survivorship bias: the universe is today's large caps, so every split
looks better than history did. Compare the allocator with the fixed
ranker on the same universe; do not read either's absolute return as
what a real investor would have earned.

    python3 -m src.pipeline.stock_allocator_data
"""

import argparse
import json
import os
from datetime import date

import pandas as pd

from src.env.stock_allocator_env import feature_stats, market_features
from src.pipeline.datasets import dataset_dir

DOWNLOAD_FROM = date(2003, 1, 1)
SPLITS = {"train": ("2005-01-01", "2018-12-31"), "val": ("2019-01-01", "2023-10-30"),
          "test": ("2023-10-31", None)}
WARM_UP = 400  # rows before a split: the ranker needs 253 and the observation 60 more


def stock_tickers():
    """The fixed list of about a hundred large caps the dataset (and the trained agents) were built on."""
    from src.service.universe import CORE_STOCKS

    return list(CORE_STOCKS)


def download(tickers, start: date, end: date) -> pd.DataFrame:
    from src.service.market_data import YahooMarketData

    adjusted = YahooMarketData().history(tickers, start, end).adjusted
    return adjusted.dropna(axis=1, how="all").dropna(axis=0, how="all")


def split_frames(prices: pd.DataFrame) -> dict:
    """Each split's rows plus WARM_UP earlier rows (in_split = 0), with a date column."""
    frames = {}
    for name, (first, last) in SPLITS.items():
        inside = (prices.index >= pd.Timestamp(first)) & (
            prices.index <= pd.Timestamp(last) if last else True)
        rows = inside.nonzero()[0]
        if len(rows) == 0:
            raise ValueError(f"No prices in the {name} split")
        start = max(0, rows[0] - WARM_UP)
        frame = prices.iloc[start:rows[-1] + 1].copy()
        frame.insert(0, "in_split", inside[start:rows[-1] + 1].astype(int))
        frame.insert(0, "date", frame.index.strftime("%Y-%m-%d"))
        frames[name] = frame.reset_index(drop=True)
    return frames


def write(prices: pd.DataFrame, out_dir: str) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    frames = split_frames(prices)
    for name, frame in frames.items():
        frame.to_csv(os.path.join(out_dir, f"{name}_data.csv"), index=False)
    train = frames["train"]
    features = market_features(train.drop(columns=["date", "in_split"]).set_index(
        pd.to_datetime(train["date"])))
    stats = {**feature_stats(features[train["in_split"].to_numpy() == 1]),
             "train_end": SPLITS["train"][1], "tickers": list(prices.columns)}
    with open(os.path.join(out_dir, "normalisation_stats.json"), "w", encoding="utf-8") as handle:
        json.dump(stats, handle, indent=2)
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--end", default=date.today().isoformat())
    args = parser.parse_args()
    prices = download(stock_tickers(), DOWNLOAD_FROM, date.fromisoformat(args.end))
    stats = write(prices, dataset_dir("stock_allocator"))
    print(f"{len(prices.columns)} stocks, {prices.index[0].date()} .. {prices.index[-1].date()}; "
          f"written to {dataset_dir('stock_allocator')} (train ends {stats['train_end']})")


if __name__ == "__main__":
    main()
