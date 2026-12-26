"""Industry Swing: signals without lookahead, the buffer, and an account that adds up."""

import numpy as np
import pytest

from src.service import industry_swing as swing


def moves(days=400, names=12, seed=0):
    return np.random.default_rng(seed).normal(0.0004, 0.01, (days, names))


def test_signals_by_hand_and_later_days_change_nothing():
    r = moves()
    s = swing.signals(r)
    assert np.isnan(s.score[250]).all() and not np.isnan(s.score[251]).any()
    past = [np.prod(1 + r[301 - n:301], axis=0) for n in swing.LOOKBACKS]
    ranks = np.mean([np.argsort(np.argsort(x)) + 1 for x in past], axis=0) / 12
    np.testing.assert_allclose(s.score[300], ranks)
    price = np.cumprod(1 + r, axis=0)
    assert (s.above[300] == (price[300] > price[101:301].mean(axis=0))).all()
    changed = r.copy()
    changed[301:] += 0.05
    np.testing.assert_array_equal(swing.signals(changed).score[:301], s.score[:301])


def test_it_keeps_the_best_five_and_buys_only_from_the_best_three():
    yes = np.ones(12, dtype=bool)
    order = list(range(12))
    assert swing.update([], order, yes) == [0, 1, 2]
    assert swing.update([4, 5, 1], order, yes) == [1, 4, 0]
    assert swing.update([2, 3, 4], order, yes) == [2, 3, 4]
    no = yes.copy()
    no[[0, 4]] = False
    assert swing.update([4], order, no) == [1, 2]  # a place stays empty rather than going to the fourth


def test_purchases_are_above_their_average_and_shorts_below():
    s = swing.signals(moves(900))
    decisions = swing.decide(s, range(260, 900, 5))
    assert any(short for _, _, short in decisions)
    for day, long, short in decisions:
        assert s.above[day, long].all() and not s.above[day, short].any() and not set(long) & set(short)
    assert all(not short for _, _, short in swing.decide(s, range(260, 900, 5), shorts=False))


def test_the_account_adds_up_day_by_day_and_fills_at_the_next_close():
    r, cash = moves(60, 3), np.full(60, 0.0001)
    orders = [(9, np.array([1 / 3, 0, -1 / 6])), (29, np.array([0, 1 / 3, -1 / 6]))]
    total, side, _ = swing.simulate(r, cash, orders, 59, 252)
    price = np.cumprod(1 + r, axis=0)
    shares, money, wealth, values = np.zeros(3), 1.0, 1.0, []
    for day in range(10, 60):
        if day > 10:
            idle = wealth - np.maximum(shares, 0) @ price[day - 1]
            borrowed = -np.minimum(shares, 0) @ price[day - 1]
            money += idle * cash[day] - borrowed * swing.BORROW / 252
            wealth = money + shares @ price[day]
        if day in (10, 30):
            new = orders[day // 30][1] * wealth / price[day]
            money += (shares - new) @ price[day] - swing.COST * np.abs(new - shares) @ price[day]
            shares = new
            wealth = money + shares @ price[day]
        values.append(wealth)
    np.testing.assert_allclose(np.cumprod(1 + total[:, 0]), values)
    assert side[0, 0] == pytest.approx(-swing.COST / 6)
    assert side[1, 0] == pytest.approx((-r[11, 2] - swing.BORROW / 252) / 6 / (1 - swing.COST / 2))


def test_many_portfolios_at_once_match_one_at_a_time():
    r, cash = moves(60, 3), np.zeros(60)
    a, b = np.array([0.3, 0.3, 0]), np.array([0, 0.5, -0.2])
    both = swing.simulate(r, cash, [(5, np.array([a, b]))], 59, 252)[0]
    for k, w in enumerate((a, b)):
        np.testing.assert_allclose(both[:, k], swing.simulate(r, cash, [(5, w)], 59, 252)[0][:, 0])
