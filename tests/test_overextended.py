"""The overextended-short test (docs/evaluations/short_overextended.md): selection, timing, hedge, stop, costs."""

import numpy as np
import pandas as pd
import pytest

from src.service import overextended_backtest as obt
from src.service.overextended_backtest import Formation, Rules


def prices(days=320, names=8, seed=0):
    """Stock i drifts up faster the larger i is, so higher i = more stretched; SPY drifts gently."""
    index = pd.bdate_range("2024-01-01", periods=days)
    rng = np.random.default_rng(seed)
    cols = {f"S{i}": 100 * np.exp(np.cumsum(rng.normal(0.0004 * i, 0.01, days))) for i in range(names)}
    cols["SPY"] = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.008, days)))
    return pd.DataFrame(cols, index=index)


def one_month(adjusted, cheapness, formed_at=260, held=21):
    days = adjusted.index
    return Formation(days[formed_at], days[formed_at + 1], days[formed_at + 1 + held], cheapness)


def test_stretch_is_price_over_its_200_day_average_from_closes_up_to_the_day():
    adjusted = prices()
    day = adjusted.index[250]
    got = obt.stretch_on(adjusted, day)
    window = adjusted.loc[:day].tail(200)
    assert got["S3"] == pytest.approx(window["S3"].iloc[-1] / window["S3"].mean() - 1)
    adjusted.loc[adjusted.index[251]:, "S3"] *= 10       # what happens after the day changes nothing
    assert obt.stretch_on(adjusted, day)["S3"] == pytest.approx(got["S3"])
    assert obt.stretch_on(adjusted, adjusted.index[100]).empty  # under 200 days: left out


def test_the_most_expensive_and_stretched_stocks_above_their_average_are_shorted():
    adjusted = prices()
    cheap = {f"S{i}": float(i) for i in range(8)}         # S0 most expensive ... S7 cheapest
    stretch = pd.Series({"S0": 0.03, "S1": 0.30, "S2": 0.0, "S3": 0.05, "S4": 0.10, "S5": 0.02, "S6": 0.01,
                         "S7": 0.40})                     # S7 most stretched, but the cheapest
    combined = obt.overpricing(cheap, stretch, "combined")
    expected = ((-pd.Series(cheap)).rank(pct=True) + stretch.rank(pct=True)) / 2
    pd.testing.assert_series_equal(combined.sort_index(), expected.sort_index(), check_names=False)
    assert combined.idxmax() == "S1"                      # 2nd most expensive and 2nd most stretched
    assert obt.overpricing(cheap, stretch, "stretch").idxmax() == "S7"
    assert obt.overpricing(cheap, stretch, "expensive").idxmax() == "S0"
    result = obt.run([one_month(adjusted, cheap)], adjusted, Rules(size=3, stop=None))
    shorted = result.holdings[0]["short"]
    assert len(shorted) == 3
    above = obt.stretch_on(adjusted.drop(columns="SPY"), adjusted.index[260]) > 0
    assert all(above[n] for n in shorted)                # only stocks above their 200-day average


def test_returns_use_the_entry_close_after_formation_and_the_hedge_is_the_basket_beta():
    adjusted = prices()
    cheap = {f"S{i}": float(i) for i in range(8)}
    f = one_month(adjusted, cheap)
    rules = Rules(size=3, stop=None, trade_cost=0.0, borrow_rate=0.0)
    row = obt.run([f], adjusted, rules).months.iloc[0]
    names = obt.run([f], adjusted, rules).holdings[0]["short"]
    basket = float((adjusted.loc[f.exit, names] / adjusted.loc[f.entry, names] - 1).mean())
    spy = float(adjusted.loc[f.exit, "SPY"] / adjusted.loc[f.entry, "SPY"] - 1)
    beta = np.clip(obt.basket_beta(adjusted, names, f.formed, "SPY"), 0.5, 2.0)
    assert row["basket"] == pytest.approx(basket) and row["beta"] == pytest.approx(beta)
    assert row["hedged"] == pytest.approx(beta * spy - basket)
    dollar = obt.run([f], adjusted, Rules(size=3, stop=None, trade_cost=0.0, borrow_rate=0.0, hedge="dollar"))
    assert dollar.months.iloc[0]["hedged"] == pytest.approx(spy - basket)


def test_a_short_that_closes_30_percent_up_is_covered_at_the_next_close():
    adjusted = prices()
    f = one_month(adjusted, {f"S{i}": float(i) for i in range(8)})
    days = adjusted.loc[f.entry:f.exit].index
    names = obt.run([f], adjusted, Rules(size=3, stop=None)).holdings[0]["short"]
    squeezed = names[0]
    path = adjusted[squeezed].copy()
    path.loc[days[5]:] = path.loc[f.entry] * np.array([1.35, 1.50] + [2.0] * (len(path.loc[days[5]:]) - 2))
    adjusted[squeezed] = path
    r, stopped = obt.short_leg(adjusted, names, f.entry, f.exit, 0.30)
    assert stopped == [squeezed] and r[squeezed] == pytest.approx(0.50)  # the close after the trigger
    r, stopped = obt.short_leg(adjusted, names, f.entry, f.exit, None)
    assert stopped == [] and r[squeezed] == pytest.approx(1.0)


def test_costs_count_every_trade_and_the_borrowing_fee():
    adjusted = prices()
    cheap = {f"S{i}": float(i) for i in range(8)}
    forms = [one_month(adjusted, cheap, 230, 20), one_month(adjusted, cheap, 251, 20)]
    free = obt.run(forms, adjusted, Rules(size=3, stop=None, trade_cost=0.0, borrow_rate=0.0)).months
    paid = obt.run(forms, adjusted, Rules(size=3, stop=None, trade_cost=0.01, borrow_rate=0.10)).months
    first = paid.iloc[0]
    days = (pd.Timestamp(first["exit"]) - pd.Timestamp(first["entry"])).days
    trades = 3 / 3 + first["hedge"]                       # three new shorts and the first hedge purchase
    assert free.iloc[0]["hedged"] - first["hedged"] == pytest.approx(0.01 * trades + 0.10 * days / 365.25)
    assert (paid["costs"] > 0).all()
