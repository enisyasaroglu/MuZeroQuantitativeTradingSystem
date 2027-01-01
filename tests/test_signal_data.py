"""The fixed data behind each signal card, built from made-up rates."""

import numpy as np
import pandas as pd
import pytest

from scripts import signal_data as sd


def rates(series):
    months = pd.date_range("2000-01-01", periods=62, freq="MS").strftime("%Y-%m-%d")
    return pd.Series([float(k) for k in range(62)] if series.startswith("IRLTLT01") else 1.0, index=months)


def test_the_yield_curve_formula_and_dates():
    table = sd.country_yield_curve(rates)
    japan = table[table["fund"] == "EWJ"].reset_index(drop=True)
    assert len(japan) == 3 and set(table["fund"]) == set(sd.COUNTRIES)
    assert japan["month"][0] == "2004-12-01"  # the 60th month
    assert japan["value"].tolist() == pytest.approx([29.5] * 3)  # 59 - 1, minus the average of -1 to 58
    assert japan["public"].tolist() == [pd.Timestamp(d) for d in ("2005-01-31", "2005-02-28", "2005-03-31")]


def test_missing_months_are_refused():
    with pytest.raises(ValueError, match="missing months"):
        sd.country_yield_curve(lambda series: rates(series).drop("2002-05-01"))


def test_fund_flows_limit_errors_undo_splits_and_wait_a_session():
    days = pd.bdate_range("2025-07-01", "2026-03-31")
    steady = pd.Series(1000.0, index=days)
    wrong = steady.copy()
    wrong["2025-11-20":"2025-12-10"] = 50.0  # a false drop, and its return
    split = steady.where(days < sd.SPLIT_DAY, 2000.0)
    growing = pd.Series(1000 * np.exp(0.01 * np.arange(len(days))), index=days)
    table = sd.fund_flows(lambda: {"EWS": wrong, "XLK": split, "EWJ": growing})
    value = {fund: part.set_index("used")["value"] for fund, part in table.groupby("fund")}
    assert value["EWS"]["2025-11-27"] == pytest.approx(-0.20)  # not log(0.05), about -3
    assert value["EWS"]["2025-12-30"] == pytest.approx(0, abs=1e-12)
    assert value["XLK"].tolist() == pytest.approx([0] * len(value["XLK"]))
    assert value["EWJ"].tolist() == pytest.approx([0.63] * len(value["EWJ"]))
    january = table[table["used"] == "2026-01-29"]
    assert (january["public"] == pd.Timestamp("2026-01-30")).all()
    assert table["used"].max() == pd.Timestamp("2026-02-26")  # March may be unfinished
