"""MuZero version five: no lookahead, an exact search, and an account that adds up."""

from itertools import product

import numpy as np
import pytest
import torch

from src.agents import muzero_v5 as v5


def market(days=700, seed=0):
    rng = np.random.default_rng(seed)
    return rng.normal(0.0004, 0.01, days), np.full(days, 0.0001)


def test_inputs_know_only_the_past():
    r, cash = market()
    x = v5.inputs(r, cash)
    assert np.isnan(x[250]).any() and np.isfinite(x[251:]).all() and x.shape[1] == 10
    changed = r.copy()
    changed[501:] *= -3
    np.testing.assert_array_equal(v5.inputs(changed, cash)[:501], x[:501])
    assert x[500, 0] == pytest.approx(np.log(np.sqrt((r[496:501] ** 2).mean() + 1e-8)))


def test_outcomes_start_after_the_fill_and_stop_with_the_data():
    r, cash = market(60)
    weeks = np.arange(4, 59, 5)
    gain, risk = v5.outcomes(r, cash, weeks)
    assert gain[0, 0] == pytest.approx((r - cash)[6:11].sum())   # checked on day 4, filled at day 5's close
    assert risk[0, 1] == pytest.approx((r[11:16] ** 2).sum())
    assert np.isnan(gain[-1]).all() and np.isfinite(gain[2]).all() and np.isnan(gain[3, -1])


def test_the_search_finds_the_best_of_all_paths(monkeypatch):
    monkeypatch.setattr(v5, "WEEKS", 4)
    rng = np.random.default_rng(1)
    gain, risk = rng.normal(0.001, 0.004, (6, 4)), rng.uniform(1e-4, 2e-3, (6, 4))
    ours = v5.values(gain, risk, 3.0, weeks=4)
    for row in range(6):
        best = {}
        for path in product(range(5), repeat=4):
            h = v5.HOLDINGS[list(path)]
            worth = (h * gain[row] - 1.5 * h ** 2 * risk[row] - v5.SPREAD / 52 * np.maximum(h - 1, 0)).sum()
            worth -= v5.COST * np.abs(np.diff(h)).sum()
            best[path[0]] = max(best.get(path[0], -9), worth)
        np.testing.assert_allclose(ours[row], [best[i] for i in range(5)])


def test_it_holds_less_when_risk_is_high_and_does_not_trade_for_nothing():
    gain, risk = np.full((3, 8), 0.0015), np.full((3, 8), 0.0005)
    risk[1] = 0.004
    charge = 3.0
    held = v5.choose(gain, risk, charge)
    assert held[1] == 0.5 and held[0] > held[1] and held[2] > held[1]
    assert (v5.choose(np.zeros((5, 8)), np.zeros((5, 8)), charge) == 1.0).all()


def test_the_account_adds_up_with_borrowing_costs_and_drift():
    r, cash = np.array([0, 0, 0.10, -0.05, 0.20, 0.0]), np.full(6, 0.001)
    daily, share = v5.play(r, cash, [0, 3], [1.5, 1.5], 5)
    a = 1 - 1.5 * v5.COST
    stock, debt = 1.5 * a, 0.5 * a
    wealth = [a]
    for day in (2, 3, 4):
        stock, debt = stock * (1 + r[day]), debt * (1 + 0.001 + v5.SPREAD / 252)
        wealth.append(stock - debt)
    drift = abs(stock / wealth[-1] - 1.5)
    if drift > v5.DRIFT:
        wealth[-1] -= v5.COST * abs(1.5 * wealth[-1] - stock)
    np.testing.assert_allclose(np.cumprod(1 + daily)[:4], wealth)
    assert len(share) == 5 and share[0] == pytest.approx(1.5)
    np.testing.assert_allclose(v5.play(r, cash, [0], [1.0], 5)[0][1:], r[2:])


def test_it_learns_that_wild_weeks_follow_wild_weeks_and_is_repeatable(monkeypatch):
    monkeypatch.setattr(v5, "EPOCHS", 80)
    torch.set_num_threads(1)
    rng = np.random.default_rng(0)
    wave = np.repeat(rng.integers(0, 2, 60), 63)
    r = rng.normal(0.0012, np.where(wave == 1, 0.02, 0.005))
    cash, weeks = np.zeros(len(r)), np.arange(4, len(r) - 1, 5)
    x = v5.inputs(r, cash)[weeks]
    agents = [v5.Agent().fit(x, *v5.outcomes(r, cash, weeks)).calibrate() for _ in range(2)]
    seen = np.isfinite(x).all(axis=1)
    risk = agents[0].forecast(x[seen])[1][:, 0]
    now = wave[weeks[seen]] == 1
    assert risk[now].mean() > 4 * risk[~now].mean()
    np.testing.assert_array_equal(risk, agents[1].forecast(x[seen])[1][:, 0])
    assert abs(v5.choose(*agents[0].unseen, agents[0].charge).mean() - 1) < 0.05
