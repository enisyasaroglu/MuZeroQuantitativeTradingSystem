"""The C++ engine gives the same answers as the Python loop it copies, and refuses bad input."""

import numpy as np
import pytest

from src.service import industry_swing as swing

engine = pytest.importorskip("cpp.backtest_engine", reason="not compiled; see cpp/README.md")


def example(days=600, assets=12, copies=20, seed=0, every=5):
    rng = np.random.default_rng(seed)
    orders = [(day, rng.choice([-1 / 6, 0, 0, 1 / 3], (copies, assets))) for day in range(10, days - 1, every)]
    return rng.normal(0.0004, 0.01, (days, assets)), np.full(days, 0.0001), orders


@pytest.mark.parametrize("assets", [1, 3, 9, 12])
@pytest.mark.parametrize("cost", [0, swing.COST, 0.01])
def test_it_matches_python(assets, cost):
    returns, cash, orders = example(assets=assets, seed=assets)
    ours = engine.simulate(returns, cash, orders, 590, 252.0, cost)
    for mine, reference in zip(ours, swing.simulate(returns, cash, orders, 590, 252.0, cost)):
        assert mine.shape == reference.shape
        np.testing.assert_allclose(mine, reference, rtol=0, atol=1e-12)


def test_the_default_costs_are_the_same():
    returns, cash, orders = example()
    np.testing.assert_allclose(engine.simulate(returns, cash, orders, 599, 252)[1],
                               swing.simulate(returns, cash, orders, 599, 252)[1], rtol=0, atol=1e-12)


def test_one_portfolio_and_other_array_layouts_work():
    returns, cash, _ = example(assets=3)
    orders = [(9, np.array([0.5, 0, -0.2])), (40, np.array([0, 1.0, 0]))]
    expected = swing.simulate(returns, cash, orders, 99, 252)[0]
    np.testing.assert_allclose(engine.simulate(np.asfortranarray(returns), cash, orders, 99, 252)[0], expected,
                               rtol=0, atol=1e-12)


def test_bad_input_is_refused_instead_of_read():
    returns, cash, orders = example(days=50, assets=3, copies=2)
    good = [returns, cash, orders, 49, 252]
    gap = returns.copy()
    gap[30, 1] = np.nan
    for position, bad in [(0, returns[0]), (0, gap), (1, cash[:-1]), (2, []), (2, orders[::-1]), (2, orders[:1] * 2),
                          (2, [(-5, orders[0][1])]), (2, [(10, np.ones((2, 4)))]),
                          (2, [orders[0], (20, np.ones((3, 3)))]), (3, 50), (3, 5), (4, 0)]:
        arguments = list(good)
        arguments[position] = bad
        with pytest.raises(ValueError):
            engine.simulate(*arguments)
