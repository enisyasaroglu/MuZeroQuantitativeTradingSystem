"""Valuation agent: point-in-time EDGAR figures (fundamentals.py) and the verdicts (valuation.py)."""

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from src.service.fundamentals import Edgar, Facts
from src.service.market_data import PriceHistory
from src.service.valuation import assess_all, refresh, split_factor


def entry(start, end, val, filed, form="10-Q", accn="a"):
    e = {"end": end.isoformat(), "val": val, "filed": filed.isoformat(), "form": form, "accn": accn}
    if start is not None:
        e["start"] = start.isoformat()
    return e


def company(quarterly, years=range(2014, 2027), shares=1_000.0, cover_shares=None, debt=0.0, cash=0.0,
            equity=500.0):
    """A calendar-year company reporting `quarterly` items {concept: value per quarter} as 10-Q
    year-to-date figures (filed 40 days after the quarter) and 10-K annual figures (filed 60 days after)."""
    facts = {}
    for concept, per_quarter in quarterly.items():
        rows = []
        for y in years:
            start = date(y, 1, 1)
            for q, end in enumerate([date(y, 3, 31), date(y, 6, 30), date(y, 9, 30)], 1):
                rows.append(entry(start, end, per_quarter * q, end + timedelta(days=40)))
            rows.append(entry(start, date(y, 12, 31), per_quarter * 4, date(y + 1, 3, 1), "10-K"))
        facts[concept] = {"units": {"USD": rows}}
    instants = {"LongTermDebt": debt, "CashAndCashEquivalentsAtCarryingValue": cash, "StockholdersEquity": equity,
                "CommonStockSharesOutstanding": shares}
    for concept, value in instants.items():
        rows = []
        for y in years:
            for end in (date(y, 3, 31), date(y, 6, 30), date(y, 9, 30), date(y, 12, 31)):
                rows.append(entry(None, end, value, end + timedelta(days=40)))
        facts[concept] = {"units": {"shares" if concept.startswith("Common") else "USD": rows}}
    data = {"facts": {"us-gaap": facts, "dei": {}}}
    if cover_shares:
        data["facts"]["dei"]["EntityCommonStockSharesOutstanding"] = {"units": {"shares": [
            entry(None, date(2026, 10, 20), v, date(2026, 10, 30), accn="x") for v in cover_shares]}}
    return data


def test_trailing_twelve_months_from_year_to_date_figures():
    data = company({"Revenues": 100.0, "NetIncomeLoss": 10.0})
    # make 2026 grow: Q1-Q3 at 120 a quarter
    rows = data["facts"]["us-gaap"]["Revenues"]["units"]["USD"]
    for e in rows:
        if e["start"] == "2026-01-01" and e["form"] == "10-Q":
            e["val"] = 120.0 * {"2026-03-31": 1, "2026-06-30": 2, "2026-09-30": 3}[e["end"]]
    f = Facts.from_companyfacts(data)
    assert f.flow("revenue", date(2026, 11, 30)) == pytest.approx(400 + 360 - 300)  # 2025 + YTD - prior YTD
    # point in time: before the Q3 report was filed, the TTM ends at Q2
    assert f.flow("revenue", date(2026, 8, 31)) == pytest.approx(400 + 240 - 200)
    assert f.flow("net_income", date(2026, 3, 15)) == pytest.approx(40)  # the 10-K filed on 1 March
    assert f.flow("revenue", date(2013, 6, 1)) is None  # nothing filed yet


def test_restatements_are_ignored_and_old_figures_go_stale():
    data = company({"Revenues": 100.0}, years=range(2014, 2020))
    data["facts"]["us-gaap"]["Revenues"]["units"]["USD"].append(
        entry(date(2019, 1, 1), date(2019, 12, 31), 999.0, date(2021, 3, 1), "10-K"))  # restated later
    f = Facts.from_companyfacts(data)
    assert f.flow("revenue", date(2020, 5, 1)) == pytest.approx(400)
    assert f.flow("revenue", date(2022, 5, 1)) is None  # nothing new for over 200 days


def test_shares_add_up_share_classes_and_splits_scale_them():
    f = Facts.from_companyfacts(company({"Revenues": 1.0}, cover_shares=[600.0, 400.0]))
    assert f.shares(date(2026, 11, 30)) == (1000.0, date(2026, 10, 20))
    splits = pd.Series([0.0, 10.0, 0.0], index=pd.to_datetime(["2026-01-02", "2026-06-10", "2026-07-01"]))
    assert split_factor(splits, date(2026, 1, 1)) == 10.0
    assert split_factor(splits, date(2026, 6, 10)) == 1.0


def prices(days, start_price=100.0, drift=0.0003, seed=0):
    rng = np.random.default_rng(seed)
    path = start_price * np.exp(np.cumsum(drift + 0.01 * rng.standard_normal(len(days))))
    return pd.Series(path, index=days)


def universe(as_of=date(2026, 11, 30)):
    days = pd.bdate_range("2014-06-02", as_of.isoformat())
    names = ["AAA", "BBB", "CCC", "DDD", "EEE"]
    # same business, same shares; only the price differs: AAA trades far below its history and peers
    close = pd.DataFrame({t: prices(days, seed=i) for i, t in enumerate(names)})
    close["AAA"] = close["AAA"] * np.where(days >= pd.Timestamp("2026-06-01"), 0.35, 1.0)
    close["EEE"] = close["EEE"] * np.where(days >= pd.Timestamp("2026-06-01"), 3.0, 1.0)
    facts = {t: Facts.from_companyfacts(company({"Revenues": 100.0, "NetIncomeLoss": 10.0,
                                                 "OperatingIncomeLoss": 14.0,
                                                 "NetCashProvidedByUsedInOperatingActivities": 13.0,
                                                 "PaymentsToAcquirePropertyPlantAndEquipment": 3.0},
                                                shares=10.0, debt=50.0, cash=20.0)) for t in names}
    return facts, close, {t: "Industrials" for t in names}, as_of


def test_a_stock_far_below_its_history_and_peers_is_cheap_and_one_far_above_is_expensive():
    facts, close, sectors, as_of = universe()
    found = {a.ticker: a for a in assess_all(facts, close, close, None, sectors, as_of)}
    assert found["AAA"].verdict == "cheap" and found["AAA"].value_score >= 70
    assert found["EEE"].verdict == "expensive" and found["EEE"].value_score <= 30
    aaa = found["AAA"]
    assert aaa.metrics["earnings_yield"] == pytest.approx(40 / (10 * close["AAA"].iloc[-1]))
    assert aaa.percentiles["earnings_yield"]["peers"] == 4
    assert aaa.reasons and "cheaper than" in aaa.reasons[0]["text"]
    # a cheap stock whose price has collapsed carries a value-trap warning
    assert any("value trap" in r["text"] for r in aaa.reasons)


def test_losses_cannot_be_ranked_by_yield():
    facts, close, sectors, as_of = universe()
    facts["BBB"] = Facts.from_companyfacts(company({"Revenues": 100.0, "NetIncomeLoss": -10.0,
                                                    "NetCashProvidedByUsedInOperatingActivities": -5.0}))
    found = {a.ticker: a for a in assess_all(facts, close, close, None, sectors, as_of)}
    assert found["BBB"].verdict == "cant_assess" and found["BBB"].value_score is None


class FakeEdgar(Edgar):
    def __init__(self, data):
        super().__init__(agent="test", fetch=self.serve)
        self.data = data

    def serve(self, url):
        if url.endswith("company_tickers.json"):
            return {str(i): {"cik_str": i + 1, "ticker": t} for i, t in enumerate(self.data)}
        cik = int(url.split("CIK")[1].split(".")[0])
        return self.data[list(self.data)[cik - 1]]


class FakeMarket:
    def __init__(self, close):
        self.close = close

    def history(self, tickers, start, end):
        c = self.close[list(tickers)]
        return PriceHistory(c, c, None, None, splits=pd.DataFrame(0.0, index=c.index, columns=c.columns))


def test_refresh_records_verdicts_once_and_the_api_serves_them(tmp_path):
    from fastapi.testclient import TestClient

    from src.service.api import create_app
    from src.service.config import Settings
    from src.service.store import Store
    from src.service.universe import Instrument

    _, close, _, as_of = universe()
    raw = {t: company({"Revenues": 100.0, "NetIncomeLoss": 10.0, "OperatingIncomeLoss": 14.0},
                      shares=10.0) for t in close}
    stocks = [Instrument(t, f"{t} Inc", "equity", "stock", "Industrials") for t in close]
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'trading.db'}")
    store = Store(settings.database_url)
    found = refresh(store, FakeEdgar(raw), FakeMarket(close), as_of, stocks, log=lambda *_: None)
    assert len(found) == 5
    assert store.save_assessments([a.to_dict() for a in found]) == 0  # the ledger is never overwritten

    client = TestClient(create_app(store, settings, research_root=str(tmp_path), ui_dir=str(tmp_path)))
    listing = client.get("/api/valuation").json()
    assert listing["as_of"] == as_of.isoformat() and len(listing["stocks"]) == 5
    detail = client.get("/api/valuation/aaa").json()
    assert detail["verdict"] == "cheap" and detail["reasons"] and len(detail["history"]) == 1
    assert client.get("/api/valuation/ZZZ").status_code == 404


def test_a_stock_without_usable_filings_is_reported_not_dropped():
    facts, close, sectors, as_of = universe()
    data = company({"Revenues": 100.0, "NetIncomeLoss": 10.0})
    data["facts"]["us-gaap"].pop("CommonStockSharesOutstanding")
    facts["CCC"] = Facts.from_companyfacts(data)
    found = {a.ticker: a for a in assess_all(facts, close, close, None, sectors, as_of)}
    assert found["CCC"].verdict == "cant_assess" and "share count" in found["CCC"].reasons[0]["text"]
    assert len(found) == 5


def test_a_foreign_filer_is_named_as_such():
    facts, close, sectors, as_of = universe()
    data = {"facts": {"ifrs-full": {"Revenue": {"units": {"EUR": [
        entry(date(2025, 1, 1), date(2025, 12, 31), 100.0, date(2026, 3, 1), "20-F")]}}}}}
    facts["DDD"] = Facts.from_companyfacts(data)
    found = {a.ticker: a for a in assess_all(facts, close, close, None, sectors, as_of)}
    assert found["DDD"].verdict == "cant_assess" and "foreign company" in found["DDD"].reasons[0]["text"]


def test_the_long_short_backtest_buys_cheap_shorts_expensive_and_trades_the_next_session():
    from src.service import valuation_backtest as vbt

    facts, close, sectors, as_of = universe()
    close["SPY"] = close["BBB"]
    rules = vbt.Rules(size=1, buckets=5)
    result = vbt.run(facts, close, close, None, sectors, date(2026, 6, 1), as_of, rules)
    june = result.months.loc[date(2026, 6, 30)]
    held = next(h for h in result.holdings if h["formed"] == "2026-06-30")
    assert held["long"] == ["AAA"] and held["short"] == ["EEE"]  # AAA fell to 35%, EEE tripled
    entry, exit_ = pd.Timestamp(june["entry"]), pd.Timestamp(june["exit"])
    assert entry == pd.Timestamp("2026-07-01") and exit_ == pd.Timestamp("2026-08-03")  # next sessions
    gain = lambda t: close.loc[exit_, t] / close.loc[entry, t] - 1  # noqa: E731
    expected = gain("AAA") - gain("EEE")
    assert june["long_short"] == pytest.approx(expected - june["costs"])
    rep = vbt.report(result)
    assert rep["verdict"] in ("passes", "fails") and "q1" in rep["quintiles"]
    assert "Long-short, after costs" in vbt.markdown(rep)


def test_a_forward_basket_is_formed_from_the_ledger_and_tracked_from_the_next_session(tmp_path):
    from src.service import baskets
    from src.service.store import Store

    facts, close, sectors, as_of = universe(date(2026, 9, 30))
    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    store.save_assessments([a.to_dict() for a in assess_all(facts, close, close, None, sectors, as_of)])
    with pytest.raises(ValueError, match="scored stocks"):
        baskets.form(store, size=30)
    basket = baskets.form(store, size=1)
    assert [m["ticker"] for m in basket["members"]] == ["AAA", "EEE"]  # cheapest long, dearest short

    _, later, _, _ = universe(date(2026, 11, 30))
    later["SPY"] = later["BBB"]
    perf = baskets.performance(basket, later)
    assert perf["entry"] == "2026-10-01"  # the session after the verdicts
    entry, last = pd.Timestamp("2026-10-01"), later.index[-1]
    gain = lambda t: later.loc[last, t] / later.loc[entry, t] - 1  # noqa: E731
    costs = 0.0012 * 2 + 0.005 * (last - entry).days / 365.25
    assert perf["curve"][-1]["long_short"] - 1 == pytest.approx(gain("AAA") - gain("EEE") - costs)
    assert [c["reached"] for c in perf["checkpoints"]] == [True, False, False]
    assert baskets.performance(basket, later.loc[:"2026-09-30"])["status"] == "waiting"
