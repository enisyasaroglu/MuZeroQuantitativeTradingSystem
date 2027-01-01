"""The NYSE calendar, waiting for a session's prices, and Alpaca order handling under failures."""

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest

from src.service.alpaca import AlpacaError, AlpacaPaper
from src.service.config import PortfolioConfig, Settings
from src.service.daily import DATA_GRACE, run_daily, trade_portfolio_day
from src.service.exchange_calendar import close_time, holidays, is_session, previous_session
from src.service.market_data import DataError, MARKET_TZ, PriceHistory, last_finished_session, session_final_at
from src.service.store import Store
from tests.test_alpaca_and_settings import FakeAlpaca, FakeResponse, FakeSession
from tests.test_service import TICKERS, FakeMarket, synthetic_prices


def test_nyse_holidays_match_the_published_calendars():
    assert sorted(holidays(2026)) == [date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16), date(2026, 4, 3),
                                      date(2026, 5, 25), date(2026, 6, 19), date(2026, 7, 3), date(2026, 9, 7),
                                      date(2026, 11, 26), date(2026, 12, 25)]
    assert sorted(holidays(2027)) == [date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15), date(2027, 3, 26),
                                      date(2027, 5, 31), date(2027, 6, 18), date(2027, 7, 5), date(2027, 9, 6),
                                      date(2027, 11, 25), date(2027, 12, 24)]
    assert date(2025, 1, 9) in holidays(2025)          # national day of mourning
    assert date(2021, 6, 18) not in holidays(2021)     # Juneteenth only from 2022
    assert date(2021, 12, 31) not in holidays(2021)    # New Year's Day 2022 on a Saturday: not observed
    assert not is_session(date(2026, 11, 28)) and is_session(date(2026, 11, 27))


def test_early_closes_and_neighbouring_sessions():
    assert close_time(date(2026, 11, 27)) == close_time(date(2026, 12, 24)) == close_time(date(2023, 7, 3))
    assert close_time(date(2026, 11, 27)).hour == 13 and close_time(date(2026, 11, 25)).hour == 16
    assert close_time(date(2027, 7, 2)).hour == 16  # July 3 is a Saturday: a full day
    assert previous_session(date(2026, 11, 26)) == date(2026, 11, 25)


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=MARKET_TZ)


def test_the_last_finished_session_skips_holidays_and_knows_early_closes():
    assert last_finished_session(at(date(2026, 11, 26), 20)) == date(2026, 11, 25)  # Thanksgiving
    assert last_finished_session(at(date(2026, 11, 27), 13, 0)) == date(2026, 11, 25)
    assert last_finished_session(at(date(2026, 11, 27), 13, 20)) == date(2026, 11, 27)  # 1pm close
    assert last_finished_session(at(date(2026, 11, 30), 9)) == date(2026, 11, 27)  # Monday morning
    assert last_finished_session(at(date(2026, 11, 30), 16, 20)) == date(2026, 11, 30)


class LateMarket(FakeMarket):
    """Prices whose newest session has not arrived yet."""

    def history(self, tickers, start, end):
        part = super().history(tickers, start, end)
        keep = part.close.index < self.full.close.index[-1]
        return PriceHistory(part.adjusted[keep], part.close[keep], {k: v[keep] for k, v in part.bars.items()})


def test_missing_prices_are_waited_for_then_reported(tmp_path):
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'trading.db'}", tickers=TICKERS)
    store = Store(settings.database_url)
    market = LateMarket(synthetic_prices(60))
    session = market.full.close.index[-1].date()
    soon = session_final_at(session) + timedelta(hours=1)
    results = run_daily(store, settings, market, now=soon)
    assert results and all(r.status == "skipped" and "waiting for" in r.message for r in results)
    assert all(store.state(r.portfolio_id).date is None for r in results)  # no older day traded instead
    with pytest.raises(DataError, match="still incomplete"):
        run_daily(store, settings, market, now=session_final_at(session) + DATA_GRACE + timedelta(minutes=1))


def test_requests_are_retried_through_outages_but_not_refusals():
    waits = []
    session = FakeSession([FakeResponse(503, {}), FakeResponse(429, {}), FakeResponse(200, [{"symbol": "SPY",
                                                                                             "qty": "3"}])])
    client = AlpacaPaper("key", "secret", session=session, sleep=waits.append)
    assert client.positions() == {"SPY": 3.0} and waits == [1.0, 3.0]

    session.responses = [FakeResponse(422, {"message": "bad symbol"})]
    with pytest.raises(AlpacaError, match="bad symbol"):
        client.positions()
    assert len(waits) == 2  # a refusal is not retried

    session.responses = [FakeResponse(503, {})] * 4
    with pytest.raises(AlpacaError) as failure:
        client.account()
    assert failure.value.transient and len(waits) == 5


class Silent:
    """A response that never arrives."""


class FlakySession(FakeSession):
    def request(self, method, url, **kwargs):
        response = super().request(method, url, **kwargs)
        if isinstance(response, Silent):
            raise TimeoutError("read timed out")
        return response


def test_an_order_that_timed_out_is_looked_up_not_sent_twice():
    found = {"client_order_id": "o1", "symbol": "SPY", "status": "accepted", "filled_qty": "0"}
    session = FlakySession([Silent(), FakeResponse(200, found)])
    client = AlpacaPaper("key", "secret", session=session, sleep=lambda s: None)
    client.submit("o1", "SPY", "buy", 2)  # timed out, but Alpaca has it
    assert [c[0] for c in session.calls] == ["POST", "GET"]

    session = FlakySession([Silent(), FakeResponse(404, {}), FakeResponse(200, {"id": "o2"})])
    client = AlpacaPaper("key", "secret", session=session, sleep=lambda s: None)
    client.submit("o2", "SPY", "buy", 2)  # timed out and never arrived: sent again
    assert [c[0] for c in session.calls] == ["POST", "GET", "POST"]


def test_unfilled_and_partly_filled_orders_are_reported(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    store.create_portfolio("paper", PortfolioConfig("equal_weight", tickers=TICKERS, broker="alpaca_paper"))
    account, history = FakeAlpaca(), synthetic_prices(60)
    days = history.close.index[-2:]
    account.refuse = {"GLD"}
    trade_portfolio_day(store, "paper", history.up_to(days[0].date()), alpaca=account)
    account.open_auction(history.close.loc[days[1]])
    spy = next(oid for oid, o in account.orders.items() if o.symbol == "SPY")
    account.orders[spy] = replace(account.orders[spy], status="partially_filled",
                                  filled_qty=account.orders[spy].filled_qty - 1)
    account.held["SPY"] -= 1
    result = trade_portfolio_day(store, "paper", history.up_to(days[1].date()), alpaca=account)
    notes = " ".join(result.notes)
    assert "GLD never reached Alpaca" in notes and "SPY: only" in notes
    statuses = {o["symbol"]: o["status"] for o in store.recent_orders("paper", 100)
                if o["date"] == days[0].date().isoformat()}
    assert statuses["GLD"] == "cancelled" and statuses["SPY"] == "partial"
    assert not [e for e in store.recent_risk_events("paper") if e["rule"] == "reconcile"]  # the ledger agrees


def test_the_finished_session_is_found_from_any_time_zone():
    night = datetime(2026, 11, 27, 1, 0, tzinfo=timezone.utc)  # 8pm ET the evening before
    assert last_finished_session(night) == date(2026, 11, 25)


class OneLateStock(FakeMarket):
    """Every asset has the newest session except the last one."""

    def history(self, tickers, start, end):
        part = super().history(tickers, start, end)
        close, adjusted = part.close.copy(), part.adjusted.copy()
        if TICKERS[-1] in close:
            close.iloc[-1, close.columns.get_loc(TICKERS[-1])] = float("nan")
            adjusted.iloc[-1, adjusted.columns.get_loc(TICKERS[-1])] = float("nan")
        return PriceHistory(adjusted, close, part.bars)


def test_one_stocks_missing_price_stops_only_the_portfolios_that_hold_it(tmp_path):
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'trading.db'}", tickers=TICKERS)
    store = Store(settings.database_url)
    store.create_portfolio("solo", PortfolioConfig("equal_weight", tickers=(TICKERS[0],)))
    market = OneLateStock(synthetic_prices(60))
    session = market.full.close.index[-1].date()
    late = session_final_at(session) + DATA_GRACE + timedelta(minutes=1)
    results = {r.portfolio_id: r for r in run_daily(store, settings, market, now=late)}
    assert results["solo"].status == "completed" and store.state("solo").date == session.isoformat()
    others = [r for pid, r in results.items() if pid != "solo"]
    assert others and all(r.status == "failed" and "still incomplete" in r.message for r in others)
