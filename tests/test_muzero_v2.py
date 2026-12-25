"""MuZero version two: no look-ahead, sensible planning, and it learns a strong planted pattern."""

import numpy as np

from src.agents import muzero_v2 as v2


def noise(days=900, seed=0):
    return np.random.default_rng(seed).normal(0.0002, 0.01, (days, 6))


def test_inputs_and_menu_only_use_the_past():
    returns = noise()
    changed = returns.copy()
    changed[501:] = 0.5
    np.testing.assert_array_equal(v2.inputs(returns, 500), v2.inputs(changed, 500))
    np.testing.assert_array_equal(v2.menu(returns, 500), v2.menu(changed, 500))


def test_training_does_not_see_beyond_its_last_day():
    returns = noise()
    changed = returns.copy()
    changed[701:] = 0.5
    first, second = v2.Agent().fit(returns, 700, every=20), v2.Agent().fit(changed, 700, every=20)
    np.testing.assert_array_equal(first.expected(returns, 690), second.expected(returns, 690))


def test_a_decision_earns_from_the_close_after_it_is_made():
    returns = np.zeros((400, 6))
    returns[301] = 0.1  # the day it is filled: not earned
    returns[302, 2] = np.log(1.05)
    np.testing.assert_allclose(v2.month_returns(returns, 300, 0), [0, 0, 0.05, 0, 0, 0], atol=1e-12)


def test_the_planner_buys_the_best_asset_but_not_when_costs_eat_the_gain():
    returns = noise() * 0.1  # little risk
    weights = v2.menu(returns, 500)
    expected = np.zeros((3, 6))
    expected[:, 3] = 0.002
    held = weights[1]
    assert v2.plan(expected, weights, held, returns, 500)[3] == 1.0
    np.testing.assert_array_equal(v2.plan(expected, weights, held, returns, 500, cost=0.05), held)


def test_planning_ahead_pays_a_cost_one_month_alone_would_not_repay():
    returns = noise() * 0.1
    weights = v2.menu(returns, 500)
    expected = np.zeros((3, 6))
    expected[:, 3] = 0.002
    held = weights[1]
    np.testing.assert_array_equal(v2.plan(expected[:1], weights, held, returns, 500, cost=0.002), held)
    assert v2.plan(expected, weights, held, returns, 500, cost=0.002)[3] == 1.0


def test_it_learns_a_strong_pattern():
    returns = noise(2600, seed=3)
    for day in range(252, len(returns)):  # last month's winners keep winning
        strength = returns[day - 21:day].sum(axis=0)
        returns[day] += 0.004 * np.sign(strength - np.median(strength))
    agent = v2.Agent().fit(returns, 2000)
    match = [np.corrcoef(agent.expected(returns, d)[0], v2.month_returns(returns, d, 0))[0, 1]
             for d in range(2070, 2570, 21)]
    assert np.mean(match) > 0.3
