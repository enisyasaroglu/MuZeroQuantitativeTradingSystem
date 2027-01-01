"""The four strategies pre-registered in docs/evaluations/four_strategies_2026_12.md."""

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.service import quality_value as qv
from src.service.code_strategy import CodeStrategy
from src.service.muzero_strategy import available_seeds
from src.service.strategies import InsufficientHistory, get_strategy

CODE = Path("docs/evaluations/code")
GOOD = {"return_on_capital": 0.20, "net_debt_to_ebit": 1.0, "momentum_12_1": 0.05, "net_income": 10.0, "equity": 50.0}


def code(name):
    return CodeStrategy(name, 1, (CODE / f"{name}.py").read_text(), 320)


def frame(**series):
    size = len(next(iter(series.values())))
    return pd.DataFrame(series, index=pd.bdate_range("2023-01-02", periods=size), dtype=float)


# ---------- quality value ----------

@pytest.mark.parametrize("change, sector, ok", [
    ({}, "Industrials", True),
    ({"return_on_capital": 0.09}, "Industrials", False),
    ({"return_on_capital": None}, "Industrials", False),
    ({"net_debt_to_ebit": 3.1}, "Industrials", False),
    ({"net_debt_to_ebit": None}, "Industrials", False),
    ({"momentum_12_1": -0.11}, "Industrials", False),
    ({"momentum_12_1": float("nan")}, "Industrials", False),
    ({"return_on_capital": None, "net_debt_to_ebit": None}, "Financials", True),   # judged on return on equity
    ({"net_income": 4.0}, "Financials", False),
    ({"equity": -5.0}, "Financials", False),
])
def test_quality_rules(change, sector, ok):
    assert qv.qualifies({**GOOD, **change}, sector) is ok


def test_pick_takes_the_cheapest_that_qualify_at_most_five_a_sector_and_twenty_in_all():
    sectors = {f"S{i:02d}": f"sector {i // 8}" for i in range(48)}   # eight stocks in each of six sectors
    scores = {t: 100.0 - i for i, t in enumerate(sectors)}
    metrics = {t: dict(GOOD) for t in sectors}
    metrics["S00"]["momentum_12_1"] = -0.5
    chosen = qv.pick(scores, metrics, sectors)
    assert chosen[:6] == ["S01", "S02", "S03", "S04", "S05", "S08"] and len(chosen) == 20
    assert max(pd.Series([sectors[t] for t in chosen]).value_counts()) == 5


def test_the_historical_test_buys_at_the_next_close_and_charges_for_what_changes(monkeypatch):
    days = pd.bdate_range("2020-01-01", "2021-05-14")
    prices = pd.DataFrame(100.0, index=days, columns=["GOOD", "BAD", "OTHER", "SPY"])
    ends = prices.index.to_series().groupby(prices.index.to_period("M")).last()
    formed = ends.loc["2021-02"]
    after = days[days > formed]
    prices.loc[after[0]:, "GOOD"] = 200.0    # doubles on the entry day: too late to earn it
    prices.loc[after[1]:, "GOOD"] = 220.0    # +10% after entry: earned
    info = {"operating_income": 20.0, "revenue": 100.0, "debt": 10.0, "equity": 50.0, "cash": 5.0, "net_income": 10.0}
    weak = {**info, "operating_income": 0.1}
    monkeypatch.setattr(qv, "yield_panel", lambda f, c, s, sec, dates: {
        d: {"GOOD": info, "BAD": weak, "OTHER": info} for d in dates})
    monkeypatch.setattr(qv, "scores_on", lambda panel, dates, i, sec: {"GOOD": 80.0, "BAD": 99.0, "OTHER": 90.0})
    months = qv.run({}, prices, prices, None, {}, {"GOOD", "BAD"}, date(2021, 2, 1), date(2021, 5, 14))
    row = months.loc[formed.date()]
    assert row["names"] == "GOOD" and row["entry"] == after[0].date()   # OTHER is not a member, BAD not profitable
    assert row["strategy"] == pytest.approx(0.10 / 20 - 0.05 * qv.TRADE_COST)
    assert row["control"] == pytest.approx(0.10 / 2 - 1.0 * qv.TRADE_COST)
    assert months.iloc[1]["strategy"] == pytest.approx(0.0)              # nothing changed, nothing charged


class Ledger:
    def __init__(self, as_of):
        self.rows = [{"ticker": t, "sector": s, "as_of": as_of, "value_score": v, "metrics": m} for t, s, v, m in (
            ("MMM", "Industrials", 80.0, GOOD), ("ADBE", "Information Technology", 95.0, GOOD),
            ("ABT", "Health Care", 99.0, {**GOOD, "return_on_capital": 0.01}), ("AOS", "Industrials", None, GOOD))]

    def latest_assessments(self):
        return self.rows


def test_the_live_strategy_holds_the_ledgers_picks_and_refuses_stale_or_future_verdicts():
    prices = frame(MMM=[1, 1], ADBE=[1, 1], ABT=[1, 1], AOS=[1, 1])   # 2023-01-02 and -03
    weights = get_strategy("quality_value", store=Ledger("2022-12-20")).target_weights(prices)
    assert weights.to_dict() == {"MMM": 0.05, "ADBE": 0.05, "ABT": 0.0, "AOS": 0.0}
    for as_of in ("2022-11-01", "2023-01-04"):
        with pytest.raises(InsufficientHistory, match="valuation"):
            get_strategy("quality_value", store=Ledger(as_of)).target_weights(prices)


# ---------- downtrend short ----------

def test_downtrend_short_needs_both_conditions():
    falling = np.linspace(200, 100, 320)
    sh = np.full(320, 10.0)
    strategy = code("downtrend_short")
    assert strategy.target_weights(frame(SPY=falling, SH=sh)).to_dict() == {"SPY": 0.0, "SH": 1.0}
    assert strategy.target_weights(frame(SPY=falling[::-1], SH=sh)).sum() == 0
    crash = np.append(np.linspace(100, 200, 319), 120.0)   # below the 200-day average, the 50-day still above it
    assert strategy.target_weights(frame(SPY=crash, SH=sh)).sum() == 0


# ---------- swing pullback ----------

def test_swing_pullback_buys_a_dip_holds_it_and_sells_the_recovery_or_after_twenty_days():
    up = 100 * 1.002 ** np.arange(330)
    strategy = code("swing_pullback")

    def weight(path):
        return strategy.target_weights(frame(A=path, B=np.full(len(path), 100.0)))["A"]
    dip = np.append(up, up[-1] * 0.985 ** np.arange(1, 4))
    assert weight(up) == 0.0 and weight(dip) == pytest.approx(0.20)
    recovered = np.append(dip, dip[-1] * 1.02 ** np.arange(1, 4))
    assert weight(recovered) == 0.0
    # A slow slide that never recovers and stays above the 200-day average: sold after 20 days.
    slide = np.append(dip, dip[-1] * 0.9995 ** np.arange(1, 40))
    bought = next(n for n in range(330, 334) if weight(slide[:n]) > 0)
    assert all(weight(slide[:bought + n]) > 0 for n in range(20)) and weight(slide[:bought + 20]) == 0.0


def test_swing_pullback_scales_six_open_trades_to_the_whole_portfolio():
    up = 100 * 1.002 ** np.arange(330)
    dip = np.append(up, up[-1] * 0.985 ** np.arange(1, 4))
    weights = code("swing_pullback").target_weights(frame(**{t: dip for t in "ABCDEF"}))
    assert weights.tolist() == pytest.approx([1 / 6] * 6)


# ---------- muzero advanced ----------

@pytest.mark.skipif(len(available_seeds()) < 2, reason="MuZero model files not present")
def test_muzero_advanced_averages_its_copies_then_cuts_for_volatility():
    strategy = get_strategy("muzero_ensemble")
    assets = list(strategy.required_tickers)
    rng = np.random.default_rng(0)
    prices = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0, 0.02, (60, 6)), axis=0)), columns=assets,
                          index=pd.bdate_range("2024-01-01", periods=60))

    class Copy:
        def __init__(self, asset):
            self.asset = asset

        def target_weights(self, p, context):
            return pd.Series({a: float(a == self.asset) for a in assets})
    fresh = type(strategy)()
    fresh.copies = [Copy(assets[0]), Copy(assets[0]), Copy(assets[1])]
    mix = pd.Series({a: {0: 2 / 3, 1: 1 / 3}.get(i, 0.0) for i, a in enumerate(assets)})
    vol = (prices.pct_change().iloc[-21:] @ mix).std() * np.sqrt(252)
    assert vol > 0.10
    pd.testing.assert_series_equal(fresh.target_weights(prices, None), mix * 0.10 / vol)
    fresh.target_vol = 0.40
    pd.testing.assert_series_equal(fresh.target_weights(prices, None), mix * min(1, 0.40 / vol))
