"""The signal test tool (docs/evaluations/signal_test.md), on made-up markets only."""

import json

import numpy as np
import pandas as pd
import pytest

from scripts import signal_test as st


@pytest.fixture(scope="module")
def returns():
    days = pd.bdate_range("1999-06-01", "2020-12-31")
    r = np.random.default_rng(0).normal(0, 0.01, (len(days), 12)) * np.linspace(0.5, 2, 12)
    table = pd.DataFrame(r, days, [f"F{i}" for i in range(12)])
    table.iloc[:1500, 11] = np.nan  # one fund starts later
    return table


@pytest.fixture(scope="module")
def months(returns):
    return st.Months(returns)


def test_a_month_starts_at_the_close_after_the_decision(returns, months):
    m = 30
    i, j = months.rows[m], months.rows[m + 1]
    assert returns.index[i].month != returns.index[i - 1].month
    expected = np.expm1(returns.iloc[i + 2:j + 2, 0].sum())  # the purchase day's own return is not earned
    assert months.earned[m, 0] == pytest.approx(expected)


def test_a_fund_joins_after_a_year_of_history(returns, months):
    joined = months.rows[int(np.argmax(months.known[:, 11]))]
    assert joined >= 1500 + st.YEAR - 1
    assert np.isnan(months.scaled[~months.known]).all()


def test_only_values_public_before_the_decision_day_are_used(months):
    day = months.days[10]
    table = pd.DataFrame({"fund": ["F0", "F0", "F0"], "value": [1.0, 2.0, 3.0],
                          "public": [day - pd.Timedelta(days=40), day - pd.Timedelta(days=1), day]})
    known = st.as_known(table, months)[:, 0]
    assert known[10] == 2.0  # not the value published that same day
    assert known[11] == 3.0
    assert np.isnan(known[:9]).all()


def test_bad_tables_are_refused(months):
    row = {"fund": "F0", "public": "2010-01-01", "value": 1.0}
    with pytest.raises(ValueError, match="Not among"):
        st.as_known(pd.DataFrame([{**row, "fund": "XYZ"}]), months)
    with pytest.raises(ValueError, match="two values"):
        st.as_known(pd.DataFrame([row, row]), months)


def test_changing_the_future_changes_nothing_earlier(returns, months):
    rng = np.random.default_rng(1)
    table = pd.DataFrame([{"fund": f, "public": d, "value": rng.normal()}
                          for d in months.days - pd.Timedelta(days=3) for f in months.funds])
    m = 100
    cut = returns.index[months.rows[m + 1] + 1]  # the last day of month m's holding
    later_returns, later_table = returns.copy(), table.copy()
    later_returns.loc[later_returns.index > cut] *= -3
    later_table.loc[later_table["public"] > months.days[m], "value"] *= -3
    changed = st.Months(later_returns)
    before, after = (st.as_known(t, months)[:m + 1] for t in (table, later_table))
    np.testing.assert_array_equal(before, after)
    np.testing.assert_array_equal(st.scores(before, months.scaled[:m + 1]), st.scores(after, changed.scaled[:m + 1]))
    np.testing.assert_array_equal(months.momentum[:m + 1], changed.momentum[:m + 1])
    np.testing.assert_array_equal(months.risk[:m + 1], changed.risk[:m + 1])
    assert not np.array_equal(months.scaled[m + 1:], changed.scaled[m + 1:], equal_nan=True)


def test_scores_worked_out_by_hand():
    outcome = np.array([[1.0, 2.0, 3.0]] * 4)
    signal = np.array([[1.0, 5.0, 9.0], [9.0, 5.0, 1.0], [1.0, 3.0, 2.0], [7.0, 7.0, 7.0]])
    assert st.scores(signal, outcome) == pytest.approx([1.0, -1.0, 0.5, 0.0])
    assert st.t_stat(np.array([1.0, 2.0, 3.0])) == pytest.approx(2 * np.sqrt(3))


def test_trading_worked_out_by_hand():
    class Two:
        earned = np.array([[0.10, 0.0, 0.0], [0.0, 0.0, 0.0]])
    # The best third is fund 0, then fund 1: buys 1, then sells 1 and buys 1.
    gain, traded = st.best_third(np.array([[3.0, 2.0, 1.0], [1.0, 3.0, 2.0]]), Two)
    third = np.array([1.1, 1.0, 1.0]) / 3.1
    all_traded = (1 + np.abs(third - 1 / 3).sum()) / 2
    assert gain == pytest.approx(12 * (0.10 - 0.10 / 3) / 2)
    assert traded == pytest.approx(12 * (3 / 2 - all_traded))


def test_a_signal_without_a_ranking_holds_everything_and_fails(months):
    result = st.judge(np.ones(months.known.shape), months)[0]
    assert (result["score"], result["t"], result["gain_before_costs"], result["passes"]) == (0, 0, 0, False)


def test_a_perfect_signal_passes_and_backwards_it_fails(months):
    assert st.judge(months.scaled, months)[0]["passes"]
    assert not any(st.judge(months.scaled, months, direction=-1)[0]["marks"].values())
    assert st.judge(-months.scaled, months, direction=-1)[0]["passes"]


@pytest.mark.parametrize("old", ["momentum", "risk"])
def test_an_old_signal_in_disguise_is_not_new(months, old):
    disguised = np.exp(3 * np.nan_to_num(getattr(months, old)))
    assert st.judge(disguised, months)[0]["t_new"] == 0


def test_too_short_or_broken_signals_are_refused(months):
    late, gap = months.scaled.copy(), months.scaled.copy()
    late[:-st.MIN_MONTHS + 1] = np.nan
    gap[50] = np.nan
    with pytest.raises(ValueError, match="rules need"):
        st.judge(late, months)
    with pytest.raises(ValueError, match="fewer than six"):
        st.judge(gap, months)


def test_the_gain_is_zero_at_the_break_even_cost(months, returns):
    signal = st.made_up(months, returns, np.random.default_rng(3), None, 0.2)
    result = st.report(signal, months)
    assert result["gain_before_costs"] - result["break_even_cost"] * result["extra_traded_a_year"] == pytest.approx(0)
    assert result["score_in_month"][1] == pytest.approx(result["score"])


def test_the_trading_limit(months, returns):
    slow, fast = (st.made_up(months, returns, np.random.default_rng(5), back, 0.0) for back in (252, 21))
    assert st.too_fast(slow, months) is None
    assert st.too_fast(fast, months) == pytest.approx(st.judge(fast, months)[0]["extra_traded_a_year"])
    assert st.too_fast(fast, months) > st.MOST_TRADED


def test_each_signal_runs_once_and_ten_at_most(tmp_path, monkeypatch, returns, months):
    pd.to_pickle({"returns": returns}, tmp_path / "panel.pkl")
    monkeypatch.setattr(st, "DATA", tmp_path / "panel.pkl")
    monkeypatch.setattr(st, "RESULTS", tmp_path / "results")
    rng = np.random.default_rng(4)
    for name, every in (("s.csv", 12), ("fast.csv", 1)):  # new values once a year, or every month
        pd.DataFrame([{"fund": f, "public": d.date(), "value": rng.normal()} for d in
                      (months.days - pd.Timedelta(days=3))[::every] for f in months.funds]).to_csv(tmp_path / name)
    card = {"name": "noise", "idea": "none", "formula": "random", "direction": 1, "source": "made up",
            "data": str(tmp_path / "s.csv")}

    def run(**changes):
        (tmp_path / "card.json").write_text(json.dumps({**card, **changes}))
        st.run(tmp_path / "card.json")

    with pytest.raises(SystemExit, match="not counted as a run"):
        run(data=str(tmp_path / "fast.csv"))
    assert not (tmp_path / "results").exists()
    run()
    saved = json.loads((tmp_path / "results" / "noise.json").read_text())
    assert saved["card"] == card and saved["test"] == 1 and not saved["result"]["passes"]
    with pytest.raises(SystemExit, match="one run"):
        run()
    with pytest.raises(SystemExit, match="direction"):
        run(name="other", direction=0)
    for k in range(9):
        (tmp_path / "results" / f"x{k}.json").write_text("{}")
    with pytest.raises(SystemExit, match="end the search"):
        run(name="eleventh")
