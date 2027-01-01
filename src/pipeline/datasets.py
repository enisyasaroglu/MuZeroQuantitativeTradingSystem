"""
Where each processed dataset lives, so scripts agree on paths.

    base         SPY, 8 technical indicators + volume + normalised return
    extended     base + 5 macro features + 3 regime probabilities
    multi_asset  the ETF universe in asset_registry.py, base features per asset
    stock_allocator  adjusted closes of the service's stock universe, for the
                 MuZero allocator over the stock ranker (written by
                 `python3 -m src.pipeline.stock_allocator_data`)

Each folder holds train_data.csv, val_data.csv, test_data.csv and
normalisation_stats.json, written by `python3 -m src.pipeline.processor`.
"""

import os

PROCESSED_ROOT = os.path.join("data", "processed")
DATASETS = {
    "base": PROCESSED_ROOT,
    "extended": os.path.join(PROCESSED_ROOT, "extended"),
    "multi_asset": os.path.join(PROCESSED_ROOT, "multi_asset"),
    "stock_allocator": os.path.join(PROCESSED_ROOT, "stock_allocator"),
}
SPLITS = ("train", "val", "test")


def dataset_dir(name: str) -> str:
    if name not in DATASETS:
        raise ValueError(f"Unknown dataset '{name}'. Choose from {sorted(DATASETS)}.")
    return DATASETS[name]


def split_path(name: str, split: str) -> str:
    if split not in SPLITS:
        raise ValueError(f"Unknown split '{split}'. Choose from {SPLITS}.")
    return os.path.join(dataset_dir(name), f"{split}_data.csv")
