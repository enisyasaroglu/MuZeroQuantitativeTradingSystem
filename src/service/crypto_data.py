"""
Crypto data for research: Binance USDT-margined perpetual futures, daily bars
and funding rates, from Binance's public archive (data.binance.vision).

The archive keeps contracts that were later delisted (LUNA, FTT, ...), so a
test on it isn't limited to today's survivors. Each monthly file is checked
against Binance's SHA-256 checksum and cached under data/crypto/, so a rerun
uses exactly the same files. Used by crypto_pump_backtest.py
(docs/evaluations/short_crypto_pumps.md); the trading platform itself has no
crypto broker.
"""

import hashlib
import io
import os
import re
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Dict, List, Optional

import pandas as pd

ARCHIVE = "https://data.binance.vision/"
LISTING = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
FOLDER = os.path.join("data", "crypto")
KLINES = "data/futures/um/monthly/klines/{symbol}/1d/"
FUNDING = "data/futures/um/monthly/fundingRate/{symbol}/"
SPOT_KLINES = "data/spot/monthly/klines/{symbol}/1d/"
_NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"


_client = None


def _get(url: str, attempts: int = 8) -> bytes:
    """One file, retried: connections through some networks drop now and then. httpx, not urllib:
    through some proxies urllib's chunked reads fail almost every time."""
    import time

    import httpx

    global _client
    if _client is None:
        _client = httpx.Client(timeout=60, headers={"User-Agent": "research-backtest"}, follow_redirects=True)
    for attempt in range(1, attempts + 1):
        try:
            response = _client.get(url)
            response.raise_for_status()
            return response.content
        except Exception:
            if attempt == attempts:
                raise
            time.sleep(3 * attempt)


def _list(prefix: str, folders: bool) -> List[str]:
    """Every key (or sub-folder) under `prefix` in the archive, following the listing's pages."""
    out, marker = [], ""
    while True:
        query = f"?prefix={prefix}&marker={marker}&max-keys=200" + ("&delimiter=/" if folders else "")
        root = ET.fromstring(_get(LISTING + query))
        if folders:
            out += [p.find(f"{_NS}Prefix").text for p in root.iter(f"{_NS}CommonPrefixes")]
        else:
            out += [c.find(f"{_NS}Key").text for c in root.iter(f"{_NS}Contents")]
        if root.find(f"{_NS}IsTruncated").text != "true":
            return out
        next_marker = root.find(f"{_NS}NextMarker")
        marker = next_marker.text if next_marker is not None else out[-1]


def symbols() -> List[str]:
    """Every USDT-margined perpetual Binance has listed, delisted ones included (dated contracts left out)."""
    found = [p.rstrip("/").split("/")[-1] for p in _list(KLINES.split("{symbol}")[0], folders=True)]
    return sorted(s for s in found if s.endswith("USDT") and "_" not in s)


def _cached(key: str, folder: str) -> bytes:
    """A monthly zip, downloaded once and checked against Binance's checksum."""
    path = os.path.join(folder, key.replace("/", os.sep))
    if os.path.exists(path):
        with open(path, "rb") as fh:
            return fh.read()
    data = _get(ARCHIVE + key)
    expected = _get(ARCHIVE + key + ".CHECKSUM").decode().split()[0]
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"checksum mismatch for {key}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "wb") as fh:
        fh.write(data)
    os.replace(path + ".part", path)
    return data


def _rows(blob: bytes) -> List[List[str]]:
    """CSV rows of a zip, without a header line (newer files have one, older ones don't)."""
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        text = z.read(z.namelist()[0]).decode()
    rows = [line.split(",") for line in text.strip().splitlines()]
    return [r for r in rows if r and re.match(r"^\d", r[0])]


def _ms(value: str) -> pd.Timestamp:
    stamp = int(float(value))
    return pd.Timestamp(stamp // 1000 if stamp > 10 ** 14 else stamp, unit="ms")  # some files use microseconds


def _bars(keys: List[str], folder: str) -> pd.DataFrame:
    records = []
    for key in sorted(keys):
        for r in _rows(_cached(key, folder)):
            records.append({"date": _ms(r[0]).normalize(), "open": float(r[1]), "high": float(r[2]),
                            "low": float(r[3]), "close": float(r[4]), "quote_volume": float(r[7])})
    if not records:
        return pd.DataFrame(columns=["open", "high", "low", "close", "quote_volume"])
    frame = pd.DataFrame(records).drop_duplicates("date", keep="last").set_index("date").sort_index()
    return frame


def _funding(keys: List[str], folder: str) -> pd.Series:
    """Funding rate per payment time (positive: longs pay shorts)."""
    points = {}
    for key in sorted(keys):
        for r in _rows(_cached(key, folder)):
            points[_ms(r[0])] = float(r[-1])
    return pd.Series(points, dtype=float).sort_index()


def load(symbol_list: Optional[List[str]] = None, folder: str = FOLDER, workers: int = 8,
         progress: Callable[[str], None] = print) -> Dict[str, dict]:
    """{symbol: {"bars": daily DataFrame, "funding": Series}} for every perpetual (or `symbol_list`)."""
    wanted = symbol_list or symbols()

    def one(symbol):
        bar_keys = [k for k in _list(KLINES.format(symbol=symbol), folders=False) if k.endswith(".zip")]
        fund_keys = [k for k in _list(FUNDING.format(symbol=symbol), folders=False) if k.endswith(".zip")]
        return symbol, {"bars": _bars(bar_keys, folder), "funding": _funding(fund_keys, folder)}

    out = {}
    with ThreadPoolExecutor(workers) as pool:
        for i, (symbol, data) in enumerate(pool.map(one, wanted), 1):
            if len(data["bars"]):
                out[symbol] = data
            if i % 50 == 0:
                progress(f"crypto data: {i}/{len(wanted)} contracts")
    return out


def spot_btc(folder: str = FOLDER) -> pd.Series:
    """Bitcoin's daily spot closes (BTCUSDT), for its 200-day average before the perpetual existed."""
    keys = [k for k in _list(SPOT_KLINES.format(symbol="BTCUSDT"), folders=False) if k.endswith(".zip")]
    return _bars(keys, folder)["close"]


def fingerprint(data: Dict[str, dict]) -> str:
    """SHA-256 of every bar and funding value, so a report names exactly the data it used."""
    digest = hashlib.sha256()
    for symbol in sorted(data):
        digest.update(symbol.encode())
        digest.update(pd.util.hash_pandas_object(data[symbol]["bars"], index=True).values.tobytes())
        digest.update(pd.util.hash_pandas_object(data[symbol]["funding"], index=True).values.tobytes())
    return digest.hexdigest()
