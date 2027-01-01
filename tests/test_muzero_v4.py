"""MuZero version four: no look-ahead, the plain rule's trades, fair accounting, sensible planning, and learning."""

import numpy as np
import pytest

from src.agents import muzero_v4 as v4


def market(days=900, stocks=80, seed=0, spy=0.001):
    rng = np.random.default_rng(seed)
    score = np.repeat(np.clip(rng.normal(50, 15, (days // 21 + 1, stocks)), 0, 100), 21, axis=0)[:days]
    return v4.Market(rng.normal(0.0004, 0.015, (days, stocks)), score, rng.normal(spy, 0.002, days),
                     np.cumsum(rng.normal(0, 0.05, (days, 2)), axis=0) + 5, np.full(days, 0.0001))


def altered_after(m, day):
    parts = [a.copy() for a in (m.returns, m.score, m.spy, m.economy, m.cash)]
    for part, value in zip(parts, (0.2, 1.0, -0.1, 50.0, 0.001)):
        part[day + 1:] = value
    return v4.Market(*parts)


def test_nothing_known_at_a_close_depends_on_later_days():
    m = market()
    changed, days = altered_after(m, 600), np.arange(400, 601, 5)
    np.testing.assert_array_equal(v4.inputs(m, days), v4.inputs(changed, days))
    np.testing.assert_array_equal(v4.ranks(m, 600), v4.ranks(changed, 600))
    first, second = (v4.play(x, v4.PlainRule(x, set(days)), 400, 601)[0] for x in (m, changed))
    np.testing.assert_array_equal(first, second)


def test_training_does_not_see_beyond_its_last_day():
    m = market()
    changed, days = altered_after(m, 700), np.arange(260, 900, 5)
    a, b = v4.Lessons(m, days), v4.Lessons(changed, days)
    first, second = v4.Agent(v4.Linear).fit(a, 700), v4.Agent(v4.Linear).fit(b, 700)
    first.trust = second.trust = 1.0
    np.testing.assert_array_equal(first.expected(a, 50), second.expected(b, 50))
    assert first.average == second.average


def test_the_trend_leaves_out_the_latest_month():
    m = market()
    assert v4.trend(m, 500)[3] == pytest.approx(np.prod(1 + m.returns[375:480, 3]) - 1)


def test_a_short_gains_when_the_stock_falls_pays_borrowing_and_costs_and_its_cash_earns_the_bill_rate():
    m = market(days=300)
    m = v4.Market(np.full((300, 80), -0.01), m.score, m.spy, m.economy, m.cash)
    weights = np.zeros(80)
    weights[0] = -0.5
    total, short, traded = v4.play(m, lambda day, held: (weights, False) if day == 200 else None, 200, 203)
    assert total[0] == pytest.approx(0)
    assert total[1] == pytest.approx(-0.0012 * 0.5, rel=1e-3) and traded[1] == pytest.approx(0.5)
    assert total[2] == pytest.approx(0.005 - 0.5 * 0.02 / 252) == pytest.approx(short[2])


def test_unused_slots_go_to_spy_and_nothing_is_borrowed():
    held = np.append(np.full(4, 0.3), 0.0)
    held[3] = 0.0
    new = v4.fill(np.array([np.nan, np.nan, np.nan, 0.5]), True, held)
    np.testing.assert_allclose(new, [0.3, 0.3, 0.3, 0.1, 0.0])
    np.testing.assert_allclose(v4.fill(np.array([np.nan, 0, 0, 0.1]), True, held), [0.3, 0, 0, 0.1, 0.6])
    np.testing.assert_allclose(v4.fill(np.full(4, np.nan), True, np.full(5, 0.2505)), [0.2505] * 4 + [0])


def test_the_plain_rule_buys_cheap_risers_and_shorts_expensive_fallers():
    for spy, sign in ((0.001, 1), (-0.001, -1)):
        m = market(spy=spy)
        weights, filler = v4.PlainRule(m, {500})(500, np.zeros(81))
        value, moved = v4.ranks(m, 500)
        chosen = weights != 0
        right = (value > 0.5) & (moved > 0.5) if sign > 0 else (value <= 0.5) & (moved <= 0.5)
        assert filler == (sign > 0) and chosen.sum() == min(right.sum(), 30) and right[chosen].all()
        assert set(weights[chosen]) == {1 / 30 if sign > 0 else -1 / 60}


def test_a_short_is_stopped_at_20_percent_and_stays_shut_for_four_weeks():
    m = market(spy=-0.001)
    weekly = set(range(500, 600, 5))
    short = int(np.flatnonzero(v4.PlainRule(m, weekly)(500, np.zeros(81))[0])[0])
    m.returns[501:, short] = 0.0
    m.returns[503, short] = 0.25
    m = v4.Market(m.returns, m.score, m.spy, m.economy, m.cash)
    rule, orders = v4.PlainRule(m, weekly), {}
    for day in range(500, 530):
        orders[day] = rule(day, np.zeros(81))
    assert orders[502] is None and orders[503][0][short] == 0 and np.isnan(np.delete(orders[503][0], short)).all()
    assert all(orders[day][0][short] == 0 for day in (505, 510, 515, 520))


def test_a_position_is_closed_after_four_weeks_unless_still_among_the_best():
    m = market(spy=0.001, stocks=400)
    rule = v4.PlainRule(m, set(range(500, 600, 5)))
    for day in range(500, 600):
        rule(day, np.zeros(401))
        assert all(rule.week - since < 4 for since, _ in rule.opened.values()) and len(rule.opened) <= 30


@pytest.mark.parametrize("up", [True, False])
def test_the_planner_acts_only_on_forecasts_worth_the_costs(up):
    rng = np.random.default_rng(0)
    recent, who = rng.normal(0, 0.002, (63, 90)), np.ones(90, dtype=bool)
    start = v4.equal(who) * up
    np.testing.assert_allclose(v4.plan(np.zeros((4, 90)), who, who, up, start, recent, 0.002), start)
    strong = np.tile(np.where(np.arange(90) < 30, 0.02, -0.01) * (1 if up else -1), (4, 1))
    chosen = v4.plan(strong, who, who, up, start, recent, 0.002)
    np.testing.assert_allclose(chosen, np.where(np.arange(90) < 30, 1 / 30 if up else -1 / 60, 0), atol=1e-12)
    np.testing.assert_allclose(v4.plan(strong, who, who, up, start, recent, 0.002, cost=0.2), start)


@pytest.mark.parametrize("model", [v4.Linear, v4.Network])
def test_it_learns_a_strong_pattern(model):
    m = market(2000, seed=3)
    m.returns += 0.0001 * (np.nan_to_num(m.score) - 50)
    m = v4.Market(m.returns, m.score, m.spy, m.economy, m.cash)
    lessons = v4.Lessons(m, np.arange(260, 2000, 5))
    agent = v4.Agent(model).fit(lessons, 1500)
    match = [np.corrcoef(agent.expected(lessons, i)[0], m.score[lessons.days[i]])[0, 1] for i in range(260, 330, 7)]
    assert agent.trust > 0.3 and np.mean(match) > 0.5
