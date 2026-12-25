"""MuZero version three: no look-ahead, sensible planning, and it learns a strong planted pattern."""

import numpy as np
import pytest

from src.agents import muzero_v3 as v3
from src.agents.muzero_v2 import Model


def market(days=1500, funds=9, seed=0):
    rng = np.random.default_rng(seed)
    return v3.Market(rng.normal(0.0002, 0.01, (days, funds)), rng.normal(0, 0.05, (days, 4)),
                     np.abs(rng.normal(0.02, 0.01, (days, funds))))


def altered_after(m, day):
    changed = v3.Market(m.returns.copy(), m.economy.copy(), m.payout.copy())
    changed.returns[day + 1:], changed.economy[day + 1:], changed.payout[day + 1:] = 0.3, 3.0, 0.5
    return changed


def test_inputs_only_use_the_past_and_economic_data_a_session_late():
    m = market()
    x = v3.inputs(m)
    np.testing.assert_array_equal(x[:801], v3.inputs(altered_after(m, 800))[:801])
    today = v3.Market(m.returns, m.economy.copy(), m.payout)
    today.economy[800] = 5.0
    np.testing.assert_array_equal(x[800], v3.inputs(today)[800])
    assert not np.array_equal(x[801], v3.inputs(today)[801])


def test_a_new_fund_joins_after_a_year_and_does_not_disturb_the_others_before():
    m = market()
    m.returns[:600, 0] = np.nan
    x = v3.inputs(m)
    assert np.isnan(x[850, 0]).all() and np.isfinite(x[851]).all()
    without = v3.inputs(v3.Market(m.returns[:, 1:], m.economy, m.payout[:, 1:]))
    np.testing.assert_allclose(x[700, 1:], without[700])
    held = v3.Agent(v3.Linear).fit(m, x, 1200).decide(m, x, 700, np.zeros(9))
    assert held[0] == 0 and held.sum() == pytest.approx(1)


def test_the_sensitivity_input_is_correlation_times_move():
    m = market()
    r, e = m.returns[548:800], m.economy[548:800, 2]  # up to the session before day 800
    corr = np.array([np.corrcoef(r[:, f], e)[0, 1] for f in range(9)])
    expected = corr * e[-63:].sum() / (e.std() * np.sqrt(63))
    np.testing.assert_allclose(v3.inputs(m)[800, :, 7], expected - expected.mean(), rtol=1e-3, atol=1e-6)


def test_training_does_not_see_beyond_its_last_day():
    m = market()
    changed = altered_after(m, 1200)
    x, vol = v3.inputs(m), np.full(9, 0.04)
    first = v3.Agent().fit(m, x, 1200, every=20)
    second = v3.Agent().fit(changed, v3.inputs(changed), 1200, every=20)
    first.trust = second.trust = 1.0
    np.testing.assert_array_equal(first.expected(x[1190], vol), second.expected(x[1190], vol))


def test_the_planner_tilts_to_the_best_third_unless_costs_eat_the_gain():
    recent = market().returns[:63] * 0.1
    equal = np.full(9, 1 / 9)
    np.testing.assert_allclose(v3.plan(np.zeros((3, 9)), equal, recent), equal)
    expected = np.tile(np.where(np.arange(9) < 3, 0.01, -0.005), (3, 1))
    np.testing.assert_allclose(v3.plan(expected, equal, recent), np.where(np.arange(9) < 3, 1 / 3, 0), atol=1e-12)
    np.testing.assert_allclose(v3.plan(expected, equal, recent, cost=0.05), equal)


@pytest.mark.parametrize("model", [Model, v3.Linear])
def test_it_learns_a_strong_pattern(model):
    m = market(3000, seed=3)
    for day in range(252, 3000):  # the last quarter's winners keep winning
        strength = m.returns[day - 63:day].sum(axis=0)
        m.returns[day] += 0.003 * np.sign(strength - np.median(strength))
    x = v3.inputs(m)
    agent = v3.Agent(model).fit(m, x, 2300)
    match = [np.corrcoef(agent.expected(x[d], np.ones(9))[0], v3.month_returns(m.returns, d, 0))[0, 1]
             for d in range(2370, 2970, 21)]
    assert agent.trust > 0.3 and np.mean(match) > 0.3
