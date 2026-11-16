"""
Small helpers shared by the training and evaluation scripts: seeding,
file fingerprints and JSON records.
"""

import hashlib
import json
import os
import random

import numpy as np
import torch


def set_seed(seed: int) -> None:
    """Seed every random number generator the project uses."""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def file_sha256(path: str) -> str:
    """SHA-256 of a file's bytes, read in chunks."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: str, record: dict) -> None:
    """Write a dictionary as indented JSON, creating folders as needed."""
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=4)


def load_normalisation_stats(data_path: str):
    """Training-split scaling saved next to a processed data file, if any.

    The pipeline writes normalisation_stats.json beside train_data.csv.
    Training scripts copy it into each run record so a model always
    carries the exact scaling its inputs were built with.
    """
    path = os.path.join(os.path.dirname(data_path), "normalisation_stats.json")
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)
