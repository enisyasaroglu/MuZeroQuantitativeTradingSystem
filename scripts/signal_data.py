"""
Builds the fixed data file of each signal card (docs/evaluations/signal_card_*.md), once.

    python -m scripts.signal_data country_yield_curve
    python -m scripts.signal_data fund_flows

fund_flows reads the fund companies' own download files from data/raw/signals/fund_files, saved by hand:
"Data Download" on each iShares fund page (EWJ.xls) and State Street's NAV history (xlk.xlsx). iShares
allows personal use only, so neither those files nor the result are in Git.
"""

import re
import sys
import xml.etree.ElementTree as ElementTree
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

CARDS = Path("docs/evaluations/signal_cards")
COUNTRIES = {"EWJ": "JP", "EWG": "DE", "EWU": "GB", "EWC": "CA", "EWA": "AU", "EWY": "KR", "EWQ": "FR", "EWP": "ES"}
LOCAL = Path("data/raw/signals")
SPLIT = {"XLB", "XLE", "XLK", "XLU", "XLY"}  # two for one on this day, and not adjusted in the files
SPLIT_DAY = "2025-12-05"


def fred(series):
    table = pd.read_csv(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}", na_values=".")
    table.columns = ["month", "rate"]
    return table.dropna().set_index("month")["rate"]


def country_yield_curve(fetch=fred):
    """Card 1: the 10-year rate minus the overnight rate, minus its own average of the last 60 months."""
    parts = []
    for fund, code in COUNTRIES.items():
        rates = pd.DataFrame({"long": fetch(f"IRLTLT01{code}M156N"),
                              "overnight": fetch(f"IRSTCI01{code}M156N")}).dropna()
        months = pd.to_datetime(rates.index)
        if len(months) != len(pd.date_range(months[0], months[-1], freq="MS")):
            raise ValueError(f"{fund} has missing months")
        slope = rates["long"] - rates["overnight"]
        rates["value"] = slope - slope.rolling(60).mean()
        rates["public"] = months + pd.offsets.MonthEnd(2)  # the last day of the following month
        rates.insert(0, "fund", fund)
        parts.append(rates.dropna().rename_axis("month").reset_index())
    return pd.concat(parts, ignore_index=True)


def ishares_shares(path):
    """Daily shares outstanding from an iShares file, which is Excel's older XML format."""
    text = path.read_text(encoding="utf-8-sig", errors="ignore")
    start = text.index('ss:Name="Historical"')
    sheet = text[start:text.index("</ss:Worksheet>", start)]
    rows = [re.findall(r"<ss:Data[^>]*>(.*?)</ss:Data>", row, re.S) for row in sheet.split("<ss:Row")[1:]]
    top = next(k for k, row in enumerate(rows) if "Shares Outstanding" in row)
    column = rows[top].index("Shares Outstanding")
    return _counts([(row[0], row[column]) for row in rows[top + 1:] if len(row) > column], "%b %d, %Y")


def state_street_shares(path):
    """Daily shares outstanding from a State Street .xlsx file, read without an Excel library."""
    tag = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    book = zipfile.ZipFile(path)
    text = ["".join(t.text or "" for t in item.iter(tag + "t"))
            for item in ElementTree.fromstring(book.read("xl/sharedStrings.xml"))]
    sheet = min(name for name in book.namelist() if name.startswith("xl/worksheets/sheet"))
    rows = []
    for row in ElementTree.fromstring(book.read(sheet)).iter(tag + "row"):
        cells = [(c.get("t"), c.find(tag + "v")) for c in row]
        rows.append([None if v is None else text[int(v.text)] if kind == "s" else v.text for kind, v in cells])
    return _counts([(row[0], row[2]) for row in rows if len(row) > 2], "%d-%b-%Y")


def _counts(pairs, date_format):
    days, counts = zip(*pairs)
    table = pd.Series(pd.to_numeric(pd.Series(counts), errors="coerce").to_numpy(),
                      index=pd.to_datetime(pd.Series(days), format=date_format, errors="coerce"))
    table = table[table.index.notna() & (table > 0)].sort_index()
    if table.empty or table.index.has_duplicates:
        raise ValueError("No share counts, or two for the same day")
    return table


def saved_shares():
    shares = {path.stem: ishares_shares(path) for path in sorted((LOCAL / "fund_files").glob("*.xls"))}
    shares.update({path.stem.upper(): state_street_shares(path)
                   for path in sorted((LOCAL / "fund_files").glob("*.xlsx"))})
    if len(shares) != 31:
        raise ValueError(f"The card needs 31 funds; found {len(shares)}")
    return shares


def fund_flows(fetch=saved_shares):
    """Card 2: 63 daily share count changes, each limited to 0.20, to the next-to-last session of the month."""
    parts = []
    for fund, count in fetch().items():
        if fund in SPLIT:
            count = count.where(count.index >= SPLIT_DAY, count * 2)
        flow = np.log(count).diff().clip(-0.20, 0.20).rolling(63).sum()
        month = pd.Series(count.index, index=count.index).groupby(count.index.to_period("M"))
        used, public = month.nth(-2), month.nth(-1)
        public = public[public.index.to_period("M").isin(used.index.to_period("M"))]
        parts.append(pd.DataFrame({"fund": fund, "used": used.to_numpy(), "public": public.to_numpy(),
                                   "value": flow[used.to_numpy()].to_numpy()})[:-1])  # the last month may be unfinished
    return pd.concat(parts, ignore_index=True).dropna()


SIGNALS = {"country_yield_curve": (country_yield_curve, CARDS), "fund_flows": (fund_flows, LOCAL)}


def main():
    name = sys.argv[1]
    build, folder = SIGNALS[name]
    out = folder / f"{name}.csv"
    if out.exists():
        raise SystemExit(f"Already saved, and fixed: {out}")
    build().to_csv(out, index=False, float_format="%.6f")
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
