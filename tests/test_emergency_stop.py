"""The emergency stop: one request tries every portfolio, and says which it could not stop."""

import pytest
from fastapi.testclient import TestClient

from src.service.alpaca import AlpacaError
from src.service.api import create_app
from src.service.config import PortfolioConfig, RiskLimits, Settings
from src.service.daily import trade_portfolio_day
from src.service.store import Store
from tests.test_alpaca_and_settings import FakeAlpaca
from tests.test_service import TICKERS, synthetic_prices


@pytest.fixture
def api(tmp_path):
    store = Store("sqlite://")
    for name in ("a_paused", "b_active", "c_active", "d_stopped"):
        store.create_portfolio(name, PortfolioConfig("equal_weight"))
    store.set_active("a_paused", False, "test")
    store.set_kill_switch("d_stopped", True, "stopped earlier")
    app = create_app(store, Settings(database_url="unused", api_token="secret"), research_root=str(tmp_path),
                     ui_dir=str(tmp_path))
    return TestClient(app, headers={"Authorization": "Bearer secret"}), store


def test_every_portfolio_is_stopped_active_ones_first(api):
    http, store = api
    body = http.post("/api/kill-switch", json={"reason": "market closed"}).json()
    assert body == {"stopped": ["b_active", "c_active", "a_paused"], "failed": []}
    assert all(p["kill_switch"] for p in store.list_portfolios())
    assert store.portfolio("b_active")["kill_reason"] == "market closed"
    assert store.portfolio("d_stopped")["kill_reason"] == "stopped earlier"  # already stopped: left as it was


def test_one_failure_does_not_leave_the_others_running(api, monkeypatch):
    http, store = api
    engage = store.set_kill_switch

    def flaky(portfolio_id, *args, **kwargs):
        if portfolio_id == "b_active":
            raise RuntimeError("database is locked")
        return engage(portfolio_id, *args, **kwargs)

    monkeypatch.setattr(store, "set_kill_switch", flaky)
    response = http.post("/api/kill-switch", json={"reason": "test"})
    assert response.status_code == 200
    assert response.json() == {"stopped": ["c_active", "a_paused"],
                               "failed": [{"portfolio_id": "b_active", "error": "database is locked"}]}
    assert not store.portfolio("b_active")["kill_switch"] and store.portfolio("c_active")["kill_switch"]


def test_it_needs_the_token_and_a_reason(api):
    http, store = api
    assert http.post("/api/kill-switch", json={"reason": "x"}, headers={"Authorization": ""}).status_code == 401
    assert http.post("/api/kill-switch", json={}).status_code == 422
    assert not store.portfolio("b_active")["kill_switch"]


# ---------- orders already sent to Alpaca ----------

HISTORY = synthetic_prices(60)


def day(i):
    return HISTORY.up_to(HISTORY.close.index[i].date())


@pytest.fixture
def overnight(tmp_path):
    """An Alpaca portfolio that holds SPY only and has just sent orders for the next open:
    sell some SPY, buy the rest."""
    store, account = Store("sqlite://"), FakeAlpaca(cash=50_000.0)
    limits = RiskLimits(max_weight=1.0, max_drawdown=1.0, max_daily_loss=1.0)
    store.create_portfolio("sim", PortfolioConfig("equal_weight", tickers=TICKERS))
    store.create_portfolio("paper", PortfolioConfig("equal_weight", tickers=TICKERS, broker="alpaca_paper",
                                                    risk=limits))
    account.held["SPY"] = 500.0
    trade_portfolio_day(store, "paper", day(-3), alpaca=account)
    assert {side for side, _ in account.sides.values()} == {"buy", "sell"}
    app = create_app(store, Settings(database_url="unused", api_token="secret"), research_root=str(tmp_path),
                     ui_dir=str(tmp_path), alpaca=account)
    return TestClient(app, headers={"Authorization": "Bearer secret"}), store, account


def still_open(account):
    return {account.sides[oid][0] for oid, o in account.orders.items() if o.status == "new"}


@pytest.mark.parametrize("path, body", [("/api/kill-switch", {"reason": "test"}),
                                        ("/api/portfolios/paper/kill-switch", {"reason": "test", "engaged": True})])
def test_a_stop_withdraws_buys_already_sent_to_alpaca(overnight, path, body):
    http, store, account = overnight
    assert http.post(path, json=body).status_code == 200
    assert still_open(account) == {"sell"}  # as in the simulator: a sale lowers the risk, so it stays
    account.open_auction(HISTORY.close.iloc[-2])
    assert set(account.positions()) == {"SPY"} and account.held["SPY"] < 500  # nothing was bought
    trade_portfolio_day(store, "paper", day(-2), alpaca=account)
    account.open_auction(HISTORY.close.iloc[-1])
    assert account.positions() == {}  # the next decision sells the rest


def test_a_buy_that_could_not_be_withdrawn_is_reported_and_tried_again(overnight, monkeypatch):
    http, store, account = overnight
    cancel = account.cancel

    def refuses_tlt(order_id):
        if order_id.endswith(":TLT"):
            raise AlpacaError("order is not cancelable")
        cancel(order_id)

    monkeypatch.setattr(account, "cancel", refuses_tlt)
    body = http.post("/api/kill-switch", json={"reason": "test"}).json()
    assert body["stopped"] == ["sim"] and [f["portfolio_id"] for f in body["failed"]] == ["paper"]
    assert "TLT (order is not cancelable)" in body["failed"][0]["error"] and "GLD" not in body["failed"][0]["error"]
    assert store.portfolio("paper")["kill_switch"]
    one = http.post("/api/portfolios/paper/kill-switch", json={"reason": "test", "engaged": True})
    assert one.status_code == 502 and "TLT" in one.json()["detail"]

    monkeypatch.setattr(account, "cancel", cancel)
    assert http.post("/api/kill-switch", json={"reason": "again"}).json() == {"stopped": [], "failed": []}
    assert still_open(account) == {"sell"}


def test_an_alpaca_outage_does_not_delay_stopping_the_others(overnight, monkeypatch):
    http, store, account = overnight
    calls = []

    def unreachable(order_id):
        assert all(p["kill_switch"] for p in store.list_portfolios())  # every switch is on before Alpaca is asked
        calls.append(order_id)
        raise AlpacaError("Alpaca unreachable", transient=True)

    monkeypatch.setattr(account, "cancel", unreachable)
    body = http.post("/api/kill-switch", json={"reason": "test"}).json()
    assert body["stopped"] == ["sim"] and len(calls) == 1  # each try can take over a minute: do not repeat it per order
    assert all(s in body["failed"][0]["error"] for s in TICKERS if s != "SPY")  # every buy may still fill


def test_a_stop_while_orders_are_being_sent_withdraws_them_too(monkeypatch):
    store, account = Store("sqlite://"), FakeAlpaca()
    store.create_portfolio("paper", PortfolioConfig("equal_weight", tickers=TICKERS, broker="alpaca_paper"))
    submit = account.submit

    def stop_during_the_third(order_id, *args):
        submit(order_id, *args)
        if len(account.orders) == 3:
            store.set_kill_switch("paper", True, "stopped by hand")

    monkeypatch.setattr(account, "submit", stop_during_the_third)
    trade_portfolio_day(store, "paper", day(-1), alpaca=account)
    assert account.orders and still_open(account) == set()


def test_the_command_line_stop_withdraws_buys(overnight, monkeypatch):
    from src.service import __main__ as cli
    from src.service import alpaca

    _, store, account = overnight
    monkeypatch.setattr(cli, "Store", lambda url: store)
    monkeypatch.setattr(alpaca.AlpacaPaper, "from_env", classmethod(lambda cls: account))
    command = ["kill-switch", "on", "--portfolio", "paper", "--reason", "test"]
    assert cli.main(command) == 0 and still_open(account) == {"sell"}
