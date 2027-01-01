"""The Alpaca paper account (client, order window, the daily engine through a fake
account), the Settings page's stored values, and automatic trading in the server.
All offline: Alpaca is replaced by a fake account."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from src.service.alpaca import AlpacaError, AlpacaOrder, AlpacaPaper, in_order_window
from src.service.autotrader import AutoTrader
from src.service.config import AppSettings, PortfolioConfig, RiskLimits
from src.service.daily import run_daily, trade_portfolio_day, whole_shares
from src.execution.orders import Order, Side
from src.service.store import Store
from tests.test_service import TICKERS, FakeMarket, synthetic_prices


class FakeAlpaca:
    """A paper account: orders queue until `open_auction` fills them at the given prices."""

    def __init__(self, cash=100_000.0):
        self.cash, self.held, self.orders, self.refuse = cash, {}, {}, set()
        self.blocked = False

    def account(self):
        return {"cash": self.cash, "equity": self.cash, "status": "ACTIVE", "trading_blocked": self.blocked,
                "currency": "USD"}

    def positions(self):
        return {s: q for s, q in self.held.items() if q}

    def order(self, client_order_id):
        return self.orders.get(client_order_id)

    def cancel(self, client_order_id):
        found = self.orders.get(client_order_id)
        if found and found.status == "new":
            self.orders[client_order_id] = replace(found, status="canceled")

    def submit(self, client_order_id, symbol, side, quantity):
        assert quantity == int(quantity) and quantity > 0
        if symbol in self.refuse:
            raise AlpacaError("refused")
        self.orders[client_order_id] = AlpacaOrder(client_order_id, symbol, "new", 0.0, None)
        self.sides = getattr(self, "sides", {})
        self.sides[client_order_id] = (side, quantity)

    def open_auction(self, prices):
        for oid, found in list(self.orders.items()):
            if found.status != "new":
                continue
            side, quantity = self.sides[oid]
            price = float(prices[found.symbol])
            signed = quantity if side == "buy" else -quantity
            self.held[found.symbol] = self.held.get(found.symbol, 0.0) + signed
            self.cash -= signed * price
            self.orders[oid] = replace(found, status="filled", filled_qty=float(quantity), filled_avg_price=price)


@pytest.fixture
def linked(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    store.create_portfolio("paper", PortfolioConfig("equal_weight", tickers=TICKERS, broker="alpaca_paper"))
    return store, FakeAlpaca(), synthetic_prices(60)


def test_orders_go_to_alpaca_and_fills_come_back(linked):
    store, account, history = linked
    days = history.close.index[-3:]
    first = trade_portfolio_day(store, "paper", history.up_to(days[0].date()), alpaca=account)
    assert first.status == "completed" and "sent to Alpaca" in first.message
    sent = store.recent_orders("paper", 100)
    assert len(sent) == len(TICKERS) and all(o["quantity"] == int(o["quantity"]) for o in sent)
    prices = history.close.loc[days[0]]
    invested = sum(o["quantity"] * prices[o["symbol"]] for o in sent)
    assert 0.95 * 100_000 < invested <= 0.97 * 100_000  # buys sized on 97% of equity

    account.open_auction(history.close.loc[days[1]] * 1.002)
    second = trade_portfolio_day(store, "paper", history.up_to(days[1].date()), alpaca=account)
    assert second.status == "completed" and second.message.startswith(f"{len(TICKERS)} fills")
    state = store.state("paper")
    assert state.positions == pytest.approx(account.positions()) and state.cash == pytest.approx(account.cash)
    assert not [e for e in store.recent_risk_events("paper") if e["rule"] == "reconcile"]

    account.held["SPY"] += 3  # a trade the service did not place
    trade_portfolio_day(store, "paper", history.up_to(days[2].date()), alpaca=account)
    events = [e for e in store.recent_risk_events("paper") if e["rule"] == "reconcile"]
    assert events and "SPY" in events[0]["detail"]
    assert store.state("paper").positions["SPY"] == account.held["SPY"]  # the account is the truth


def test_unsent_and_unfilled_orders_are_recorded_as_cancelled(linked):
    store, account, history = linked
    days = history.close.index[-2:]
    account.refuse = {"GLD"}
    first = trade_portfolio_day(store, "paper", history.up_to(days[0].date()), alpaca=account)
    assert "1 refused: GLD" in first.message
    trade_portfolio_day(store, "paper", history.up_to(days[1].date()), alpaca=account)  # no auction ran
    statuses = {o["symbol"]: o["status"] for o in store.recent_orders("paper", 100)
                if o["date"] == days[0].date().isoformat()}
    assert set(statuses.values()) == {"cancelled"}
    stale = [f for oid, f in account.orders.items() if days[0].date().isoformat() in oid]
    assert stale and all(f.status == "canceled" for f in stale)  # withdrawn so they cannot fill unrecorded


def test_alpaca_portfolios_trade_live_only_and_need_keys(linked):
    store, account, history = linked
    day = history.up_to(history.close.index[-1].date())
    assert trade_portfolio_day(store, "paper", day, source="backfill", alpaca=account).status == "skipped"
    with pytest.raises(RuntimeError, match="TRADING_ALPACA_KEY_ID"):
        trade_portfolio_day(store, "paper", day)
    account.blocked = True
    with pytest.raises(RuntimeError, match="blocked"):
        trade_portfolio_day(store, "paper", day, alpaca=account)


def test_alpaca_portfolios_wait_for_the_order_window(tmp_path):
    from src.service.config import Settings

    settings = Settings(database_url=f"sqlite:///{tmp_path / 'trading.db'}", tickers=TICKERS, strategies=())
    store = Store(settings.database_url)
    store.create_portfolio("paper", PortfolioConfig("equal_weight", tickers=TICKERS, broker="alpaca_paper"))
    store.create_portfolio("sim", PortfolioConfig("equal_weight", tickers=TICKERS))
    market = FakeMarket(synthetic_prices(60))
    day = market.full.close.index[-1].date()
    early = datetime(day.year, day.month, day.day, 22, 0, tzinfo=timezone.utc)  # 5pm or 6pm ET: closed
    results = {r.portfolio_id: r for r in run_daily(store, settings, market, now=early, alpaca=FakeAlpaca())}
    assert results["paper"].status == "skipped" and "window" in results["paper"].message
    assert results["sim"].status == "completed"
    night = early + timedelta(hours=5)  # 10pm or 11pm ET: inside the window, same session
    results = {r.portfolio_id: r for r in run_daily(store, settings, market, now=night, alpaca=FakeAlpaca())}
    assert results["paper"].status == "completed"


def test_order_window_is_7pm_to_928am_eastern():
    assert not in_order_window(datetime(2026, 11, 24, 21, 0, tzinfo=timezone.utc))   # Tue 4pm ET
    assert in_order_window(datetime(2026, 11, 25, 0, 30, tzinfo=timezone.utc))       # Tue 7:30pm ET
    assert in_order_window(datetime(2026, 11, 25, 14, 0, tzinfo=timezone.utc))       # Wed 9:00am ET
    assert not in_order_window(datetime(2026, 11, 25, 14, 30, tzinfo=timezone.utc))  # Wed 9:30am ET
    assert in_order_window(datetime(2026, 11, 28, 17, 0, tzinfo=timezone.utc))       # Saturday


def test_whole_shares_round_down_and_close_whole_positions():
    orders = [Order("p:d:SPY", "d", "SPY", Side.BUY, 10.9), Order("p:d:GLD", "d", "GLD", Side.BUY, 0.6),
              Order("p:d:TLT", "d", "TLT", Side.SELL, 4.0), Order("p:d:IEF", "d", "IEF", Side.SELL, 2.7)]
    whole = {o.symbol: o.quantity for o in whole_shares(orders, {"TLT": 4.0, "IEF": 9.0})}
    assert whole == {"SPY": 10.0, "TLT": 4.0, "IEF": 2.0}  # GLD: under one share, dropped


class FakeResponse:
    def __init__(self, status, body):
        self.status_code, self._body = status, body
        self.content = b"x" if body is not None else b""

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, responses):
        self.headers, self.calls, self.responses = {}, [], list(responses)

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.responses.pop(0)


def test_client_uses_the_paper_endpoint_and_opening_auction_orders():
    session = FakeSession([FakeResponse(200, {"id": "1"}), FakeResponse(404, {"message": "not found"}),
                           FakeResponse(403, {"message": "insufficient buying power"})])
    client = AlpacaPaper("key", "secret", session=session)
    assert session.headers == {"APCA-API-KEY-ID": "key", "APCA-API-SECRET-KEY": "secret"}
    client.submit("p:2026-11-24:BRK-B", "BRK-B", "buy", 3)
    method, url, kwargs = session.calls[0]
    assert (method, url) == ("POST", "https://paper-api.alpaca.markets/v2/orders")
    assert kwargs["json"] == {"symbol": "BRK.B", "qty": "3", "side": "buy", "type": "market",
                              "time_in_force": "opg", "client_order_id": "p:2026-11-24:BRK-B"}
    assert client.order("missing") is None
    with pytest.raises(AlpacaError, match="insufficient buying power"):
        client.submit("x", "SPY", "buy", 1)
    with pytest.raises(ValueError, match="whole number"):
        client.submit("y", "SPY", "buy", 1.5)


def test_client_cancels_an_open_order_and_reports_one_it_cannot():
    order = {"id": "abc", "status": "new"}
    session = FakeSession([FakeResponse(200, order), FakeResponse(204, None),
                           FakeResponse(200, {"id": "abc", "status": "filled"}),
                           FakeResponse(200, order), FakeResponse(422, {"message": "order is not cancelable"})])
    client = AlpacaPaper("key", "secret", session=session)
    client.cancel("p:2026-11-24:SPY")
    assert session.calls[1][:2] == ("DELETE", "https://paper-api.alpaca.markets/v2/orders/abc")
    client.cancel("p:2026-11-24:SPY")  # already filled: nothing to cancel
    assert len(session.calls) == 3
    with pytest.raises(AlpacaError, match="not cancelable"):
        client.cancel("p:2026-11-24:SPY")


def test_keys_come_from_the_environment_only(monkeypatch):
    monkeypatch.delenv("TRADING_ALPACA_KEY_ID", raising=False)
    monkeypatch.delenv("TRADING_ALPACA_SECRET_KEY", raising=False)
    assert AlpacaPaper.from_env() is None
    monkeypatch.setenv("TRADING_ALPACA_KEY_ID", "k")
    assert AlpacaPaper.from_env() is None  # both keys are needed


def test_a_portfolio_on_the_paper_account_must_fill_on_the_next_session():
    with pytest.raises(ValueError, match="next_close"):
        PortfolioConfig("equal_weight", tickers=TICKERS, broker="alpaca_paper", execution="same_close").validate()
    with pytest.raises(ValueError, match="broker"):
        PortfolioConfig("equal_weight", tickers=TICKERS, broker="ibkr").validate()
    assert PortfolioConfig.from_dict({"strategy": "equal_weight", "initial_cash": 1, "fee_rate": 0,
                                      "slippage": 0, "tickers": ["SPY"]}).broker == "simulated"


# ---------- settings and automatic trading ----------

def test_settings_are_stored_and_checked(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    assert store.app_settings() == AppSettings()
    saved = store.save_app_settings(AppSettings(auto_trading=True, check_minutes=15, fee_rate=0.0005,
                                                risk=RiskLimits(max_drawdown=0.1, rebalance_frequency="monthly")))
    assert saved.auto_trading and saved.risk.max_drawdown == 0.1 and saved.risk.rebalance_frequency == "monthly"
    with pytest.raises(ValueError, match="check_minutes"):
        store.save_app_settings(AppSettings(check_minutes=1))


def test_autotrader_runs_when_due_and_never_twice_at_once(tmp_path, monkeypatch):
    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    now = [0.0]
    calls = []
    monkeypatch.setattr("src.service.autotrader.run_daily", lambda *a, **k: calls.append(1) or [])
    trader = AutoTrader(store, None, None, clock=lambda: now[0])
    trader.tick()
    assert calls == []  # off by default
    store.save_app_settings(AppSettings(auto_trading=True, check_minutes=30))
    trader.tick()
    now[0] = 29 * 60
    trader.tick()
    now[0] = 30 * 60
    trader.tick()
    assert len(calls) == 2 and trader.status["last_check"] and trader.status["last_error"] is None
    trader._run_lock.acquire()
    with pytest.raises(RuntimeError, match="in progress"):
        trader.run_once()


def test_settings_and_broker_api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from src.service.api import create_app
    from src.service.config import Settings

    settings = Settings(database_url=f"sqlite:///{tmp_path / 'trading.db'}", tickers=TICKERS, api_token="secret")
    store = Store(settings.database_url)
    auth = {"Authorization": "Bearer secret"}
    body = {"portfolio_id": "paper", "strategy": "equal_weight", "tickers": list(TICKERS), "broker": "alpaca_paper"}

    plain = TestClient(create_app(store, settings, research_root=str(tmp_path), ui_dir=str(tmp_path)))
    assert plain.get("/api/settings").json()["settings"]["check_minutes"] == 30
    assert plain.put("/api/settings", json={"auto_trading": True}).status_code == 401
    changed = plain.put("/api/settings", json={"auto_trading": True, "check_minutes": 60}, headers=auth).json()
    assert changed["settings"]["auto_trading"] and not changed["auto_trader_available"]
    assert plain.put("/api/settings", json={"check_minutes": 2}, headers=auth).status_code == 422
    assert plain.post("/api/run-daily", headers=auth).status_code == 409
    assert plain.get("/api/broker").json()["configured"] is False
    assert "not configured" in plain.post("/api/portfolios", json=body, headers=auth).json()["detail"]

    account = FakeAlpaca(cash=87_500.0)
    account.held = {"AAPL": 5.0}
    linked = TestClient(create_app(store, settings, research_root=str(tmp_path), ui_dir=str(tmp_path),
                                   alpaca=account))
    assert "reset it" in linked.post("/api/portfolios", json=body, headers=auth).json()["detail"]
    account.held = {}
    created = linked.post("/api/portfolios", json=body, headers=auth)
    assert created.status_code == 201 and store.portfolio_config("paper").initial_cash == 87_500.0
    again = linked.post("/api/portfolios", json={**body, "portfolio_id": "paper2"}, headers=auth)
    assert "already uses the paper account" in again.json()["detail"]
    linked.post("/api/portfolios/paper/active", json={"active": False, "reason": "switch"}, headers=auth)
    assert linked.post("/api/portfolios", json={**body, "portfolio_id": "paper2"}, headers=auth).status_code == 201
    resumed = linked.post("/api/portfolios/paper/active", json={"active": True, "reason": "back"}, headers=auth)
    assert resumed.status_code == 409  # two portfolios on one paper account
    status = linked.get("/api/broker").json()
    assert status["configured"] and status["portfolio"] == "paper2" and status["account"]["equity"] == 87_500.0


def test_the_trading_record_separates_days_traded_filled_in_and_missing(tmp_path):
    from src.service.daily import trading_record

    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    history = synthetic_prices(60)
    days = history.close.index[-5:]
    now = datetime.combine(days[-1].date(), datetime.min.time(), timezone.utc) + timedelta(hours=23)
    for name, sources in (("first", ["backfill", "live", "live", "backfill", "live"]),
                          ("second", ["backfill", "live", None, "live", None]),
                          ("never_live", ["backfill"] * 5), ("paused", ["live"] * 5)):
        store.create_portfolio(name, PortfolioConfig("equal_weight", tickers=TICKERS))
        for day, source in zip(days, sources):
            if source:
                assert trade_portfolio_day(store, name, history.up_to(day.date()), source=source).status == "completed"
    store.set_active("paused", False, "test")
    record = trading_record(store, now, sessions=5)
    assert [d["date"] for d in record] == [d.date().isoformat() for d in days]
    assert [(d["live"], d["filled"], d["missing"], d["skipped"]) for d in record] == [
        (0, 0, 0, 0), (2, 0, 0, 0), (1, 0, 0, 1), (1, 1, 0, 0), (1, 0, 1, 0)]


def test_the_trading_record_api_reports_the_last_error(tmp_path):
    from fastapi.testclient import TestClient

    from src.service.api import create_app
    from src.service.config import Settings

    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    settings = Settings(database_url="sqlite://", tickers=TICKERS)
    trader = AutoTrader(store, settings, None)
    trader.status["last_error"] = "DataError: late"
    where = {"research_root": str(tmp_path), "ui_dir": str(tmp_path)}
    body = TestClient(create_app(store, settings, autotrader=trader, **where)).get("/api/trading-record").json()
    assert len(body["days"]) == 20 and body["error"] == "DataError: late" and body["automatic"] is False
    assert TestClient(create_app(store, settings, **where)).get("/api/trading-record").json()["error"] is None
