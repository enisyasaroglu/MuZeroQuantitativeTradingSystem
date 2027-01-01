"""A dataset built from the cached price file must equal the one built from the download."""

import numpy as np
import pandas as pd

from src.pipeline import data_fetcher
from src.pipeline.data_fetcher import DataFetcher
from src.pipeline.processor import DataProcessor

TICKERS = ["AAA", "BBB"]


def fake_download(tickers, start, end, progress):
    """Made-up daily bars, laid out as yfinance returns them."""
    rng = np.random.default_rng(0)
    dates = pd.bdate_range(start, periods=2000, name="Date")
    frames = {}
    for ticker in tickers:
        close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, len(dates))))
        spread = close * rng.uniform(0.001, 0.02, (2, len(dates)))
        frames[ticker] = pd.DataFrame({"Open": close, "High": close + spread[0], "Low": close - spread[1],
                                       "Close": close, "Volume": rng.integers(1e6, 1e7, len(dates))}, index=dates)
    return pd.concat(frames, axis=1).swaplevel(axis=1)


def test_the_cached_file_rebuilds_the_same_dataset(tmp_path, monkeypatch):
    monkeypatch.setattr(data_fetcher.yf, "download", fake_download)
    fetcher = DataFetcher()
    fetcher.save_path = str(tmp_path)
    downloaded = fetcher.fetch_data(TICKERS, "2020-01-01", "2023-01-01", verbose=False)
    assert len(list(tmp_path.glob("*.csv"))) == 1
    cached = fetcher.fetch_data(TICKERS, "2020-01-01", "2023-01-01", verbose=False)

    prices = ["open", "high", "low", "close"]
    np.testing.assert_array_equal(cached[prices].to_numpy(), downloaded[prices].to_numpy())
    for first, again in zip(DataProcessor().process_multi_asset(downloaded),
                            DataProcessor().process_multi_asset(cached)):
        assert len(first) > 0
        pd.testing.assert_frame_equal(first, again, check_exact=True, check_dtype=False)
