"""Four Factor: the measures, ranking within a sector, choosing with a buffer, and no lookahead."""

import numpy as np
import pandas as pd
import pytest

from src.service import four_factor as ff

DAYS = pd.bdate_range("2020-01-01", periods=300)


def figures(**changes):
    return {"market_value": 1000.0, "equity": 100.0, "debt": 50.0, "cash": 30.0, "net_income": 40.0,
            "operating_income": 60.0, "earnings_yield": 0.04, "fcf_yield": 0.03, **changes}


def prices(names, seed=0):
    rng = np.random.default_rng(seed)
    return pd.DataFrame(100 * np.cumprod(1 + rng.normal(0.0005, 0.01, (300, len(names))), axis=0), DAYS, names)


def test_the_measures_by_hand():
    p = prices(["A", "Bank"])
    raw = ff.measures({"A": figures(), "Bank": figures(fcf_yield=None, operating_income=None)}, p,
                      {"A": "Energy", "Bank": "Financials"})
    moves = p["A"].pct_change().iloc[-252:]
    assert raw.at["A", "momentum"] == pytest.approx((p["A"].iloc[-22] / p["A"].iloc[-253] - 1) / moves.std())
    assert raw.at["A", "low_risk"] == pytest.approx(-moves.std())
    assert raw.at["A", "book"] == 0.1 and raw.at["A", "quality"] == pytest.approx(60 * 0.79 / 120)
    assert raw.at["Bank", "quality"] == 0.4 and np.isnan(raw.at["Bank", "cash_flow"])


def test_returns_on_capital_at_the_edges():
    assert ff.business_return(figures(cash=500.0), False) == 1.0
    assert ff.business_return(figures(cash=500.0, operating_income=-5.0), False) == -1.0
    assert ff.business_return(figures(equity=-10.0), True) is None
    assert ff.business_return(figures(equity=1.0, debt=0.0, cash=0.0), False) == 1.0


def test_a_company_missing_any_measure_is_left_out():
    names = ["A", "NoCash", "NoProfit", "NoBook", "New"]
    p = prices(names)
    p.loc[p.index[:100], "New"] = np.nan
    raw = ff.measures({"A": figures(), "NoCash": figures(fcf_yield=None), "NoProfit": figures(operating_income=None),
                       "NoBook": figures(equity=None), "New": figures()}, p, dict.fromkeys(names, "Energy"))
    assert list(raw.index) == ["A"]


def test_ranks_are_within_the_sector_and_each_factor_counts_the_same():
    raw = pd.DataFrame({"earnings": [1, 2, 3, 100, 200], "cash_flow": [1, 2, 3, np.nan, np.nan],
                        "book": [1, 2, 3, 100, 200], "momentum": [3, 2, 1, 5, 6], "quality": [1, 2, 3, 5, 6],
                        "low_risk": [-1, -2, -3, -5, -6]}, index=list("abcde"))
    ranks = ff.factor_ranks(raw, {"a": "X", "b": "X", "c": "X", "d": "Y", "e": "Y"})
    assert ranks["value"].tolist() == pytest.approx([1 / 3, 2 / 3, 1, 0.5, 1])
    assert ranks["low_risk"].tolist() == pytest.approx([1, 2 / 3, 1 / 3, 1, 0.5])


def test_equal_value_averages_tie():
    raw = pd.DataFrame({"earnings": [1, 2, 6, 3, 4, 5], "cash_flow": [2, 6, 1, 3, 4, 5], "book": [6, 1, 2, 3, 4, 5],
                        "momentum": 1, "quality": 1, "low_risk": 1}, index=list("abcdef"))
    value = ff.factor_ranks(raw, dict.fromkeys("abcdef", "X"))["value"]
    assert value["a"] == value["b"] == value["c"] == value["d"]


def test_it_holds_the_best_fifth_and_keeps_what_is_still_in_the_best_two_fifths():
    names = [f"S{i:02d}" for i in range(20)]
    sectors = dict.fromkeys(names, "X") | {"Only": "Y"}
    score = pd.Series({**{t: 1 - i / 20 for i, t in enumerate(names)}, "Only": 0.1})
    ranks = pd.DataFrame({f: score for f in ff.FACTORS})
    assert ff.choose(ranks, [], sectors) == ["S00", "S01", "S02", "S03", "Only"]
    # Seventh and eighth stay, ninth goes, and the best newcomers fill the rest.
    assert ff.choose(ranks, ["S06", "S07", "S08"], sectors) == ["S06", "S07", "S00", "S01", "Only"]
    assert ff.choose(ranks, names[:8], sectors)[:4] == names[:4]


def test_later_prices_change_nothing():
    names = [f"S{i}" for i in range(10)]
    p, sectors, known = prices(names), dict.fromkeys(names, "X"), {t: figures() for t in names}
    changed = p.copy()
    changed.iloc[280:] *= 3
    day = p.index[279]
    pd.testing.assert_frame_equal(ff.measures(known, p.loc[:day], sectors),
                                  ff.measures(known, changed.loc[:day], sectors))
