"""Quality Compounders: annual reports as filed, the quality and selling rules, choosing, and fair accounting."""

from datetime import date

import numpy as np
import pytest

from src.service import quality_compounders as qc
from src.service.fundamentals import Fact, Facts


def report(**changes):
    return {"net_income": 20.0, "revenue": 100.0, "operating_income": 30.0, "cfo": 30.0, "capex": 5.0,
            "equity": 100.0, "cash": 10.0, "debt": 20.0, **changes}


def good(**changes):
    """Newest first: operating profit has grown."""
    return [report(**changes)] + [report(operating_income=30.0 - i) for i in range(1, 5)]


def filed(names, last=2020, late=60):
    items = {}
    for name, values in names.items():
        flow = not name.startswith(("Stock", "Cash", "Long"))
        items[name] = [Fact(date(last - i, 1, 1) if flow else None, date(last - i, 12, 31), v,
                            date(last - i + 1, 1, 1 + late % 28)) for i, v in enumerate(values)]
    return Facts(items)


def test_reports_are_used_only_after_filing_and_survive_a_renamed_item():
    facts = filed({"NetIncomeLoss": [6, 5, 4, 3, 2, 1], "OperatingIncomeLoss": [6, 5, 4, 3, 2, 1],
                   "StockholdersEquity": [10] * 6})
    new, old = "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"
    facts.items[new] = filed({new: [60, 50]}).items[new]
    facts.items[old] = filed({old: [40, 30, 20, 10]}, last=2018).items[old]
    before, after = (qc.annual_reports(facts, d) for d in (date(2021, 1, 4), date(2021, 1, 5)))
    assert [r["net_income"] for r in before] == [5, 4, 3, 2, 1] and [r["net_income"] for r in after] == [6, 5, 4, 3, 2]
    assert [r["revenue"] for r in after] == [60, 50, 40, 30, 20]
    assert qc.annual_reports(facts, date(2022, 12, 31)) == []  # too old


def test_a_missing_year_leaves_fewer_reports():
    facts = filed({"NetIncomeLoss": [6, 5, 4, 3, 2, 1]})
    facts.items["NetIncomeLoss"].pop(2)
    assert len(qc.annual_reports(facts, date(2021, 6, 30))) == 2


@pytest.mark.parametrize("changes", [
    {"debt": 80.0}, {"net_income": -1.0}, {"cfo": 4.0}, {"revenue": 200.0}, {"operating_income": 26.0},
    {"operating_income": 5.0}])
def test_one_failed_test_rules_a_company_out(changes):
    assert qc.is_quality(good(), False)
    assert not qc.is_quality(good(**changes), False)


def test_returns_on_capital_and_equity():
    assert qc.business_return(report(), False) == pytest.approx(30 * 0.79 / 110)
    assert qc.business_return(report(cash=500.0), False) == 1.0
    assert qc.business_return(report(cash=500.0, operating_income=-1.0), False) == -1.0
    assert qc.business_return(report(), True) == pytest.approx(0.2)


def test_banks_are_not_judged_on_debt():
    bank = [report(operating_income=None, revenue=None, cfo=None, debt=9000.0, net_income=20.0 - i) for i in range(5)]
    assert qc.judgeable(bank, True) and not qc.judgeable(bank, False)
    assert qc.is_quality(bank, True) and qc.got_worse(bank, True) is False


def test_reasons_to_sell():
    assert qc.got_worse(good(), False) is False
    assert qc.got_worse(good(debt=100.0), False) is False  # over the buying limit, under the selling one
    assert qc.got_worse(good(debt=140.0), False) and qc.got_worse(good(net_income=-1.0), False)
    assert qc.got_worse(good(operating_income=5.0), False)
    assert qc.got_worse([], False) is None and qc.got_worse(good(equity=None), False) is None


def many(n=40):
    names = [f"S{i:02d}" for i in range(n)]
    return ({t: good() for t in names}, {t: 50.0 for t in names},
            {t: {"fcf_yield": 0.01 * i} for i, t in enumerate(names)},
            {t: f"sector {i % 8}" for i, t in enumerate(names)})


def test_it_buys_twenty_with_at_most_five_a_sector_best_yield_first():
    reports, scores, yields, sectors = many()
    sold, bought = qc.Portfolio(sectors).review([], reports, scores, yields)
    assert sold == [] and bought == [f"S{i:02d}" for i in range(39, 19, -1)]
    _, one_sector = qc.Portfolio(dict.fromkeys(sectors, "same")).review([], reports, scores, yields)
    assert len(one_sector) == 5
    scores["S39"], yields["S38"], scores["S37"] = 30.0, {}, None
    assert {"S39", "S38", "S37"}.isdisjoint(qc.Portfolio(sectors).review([], reports, scores, yields)[1])
    assert "BRK-B" not in qc.ranked({"BRK-B": good()}, {"BRK-B": 50.0}, {"BRK-B": {"fcf_yield": 1.0}}, {})


def test_it_keeps_companies_that_no_longer_qualify_and_sells_for_the_three_reasons():
    reports, scores, yields, sectors = many()
    held = [f"S{i:02d}" for i in range(20)]
    reports["S00"] = good(debt=100.0)      # would not be bought now, but is kept
    scores["S01"] = 20.0                   # expensive, not extreme
    reports["S02"] = good(net_income=-1.0)
    scores["S03"] = 10.0
    reports["S04"] = []
    book = qc.Portfolio(sectors)
    sold, bought = book.review(held, reports, scores, yields)
    assert sold == ["S02", "S03"] and len(bought) == 2 and set(sold).isdisjoint(bought)
    held = [t for t in held if t not in sold] + bought
    assert book.review(held, reports, scores, yields)[0] == ["S04"]  # missing twice in a row


def test_sizes_winners_and_spare_money():
    then = {"A": 0.16, "B": 0.05, "C": 0.05, "SPY": 0.74}
    new = qc.resize(then, dict(then), ["C"], ["D", "E"])
    assert new == {"A": 0.10, "B": 0.05, "D": 0.05, "E": 0.05, "SPY": pytest.approx(0.75)}
    full = {"A": 0.14, **{f"X{i}": 0.047 for i in range(18)}, "SPY": 0.014}
    assert qc.resize(full, full, [], ["D"])["D"] == pytest.approx(0.014)


def test_the_simulation_matches_a_day_by_day_account_and_fills_at_the_next_close():
    rng = np.random.default_rng(1)
    prices = 100 * np.cumprod(1 + rng.normal(0.0005, 0.02, (120, 3)), axis=0)
    column, targets = {"A": 0, "B": 1, "SPY": 2}, [{"A": 0.5, "SPY": 0.5}, {"B": 0.3, "SPY": 0.7}]
    returns, profit, traded = qc.simulate(prices, column, [10, 60], lambda k, then, now: targets[k])
    shares, money, values = np.zeros(3), 1.0, []
    for day in range(11, 120):
        worth = money if day == 11 else shares @ prices[day]
        if day in (11, 61):
            target = np.array([targets[day // 61].get(t, 0.0) for t in column])
            now = shares * prices[day] / worth
            worth *= 1 - qc.TRADE_COST * np.abs(target - now).sum()
            shares = worth * target / prices[day]
        values.append(worth)
    np.testing.assert_allclose(np.cumprod(1 + returns), values)
    assert len(returns) == 109 and traded[0] == pytest.approx(1.0)
    costs = 1.0 * qc.TRADE_COST + values[50] / (1 - qc.TRADE_COST * traded[1]) * qc.TRADE_COST * traded[1]
    assert sum(profit.values()) - costs == pytest.approx(values[-1] - 1)
