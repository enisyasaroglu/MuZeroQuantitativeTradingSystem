"""Alerts: routing, no repeats, failures that never stop trading, and what the daily run reports."""

import pytest

from src.service.alerts import Alerts, Email, Telegram, channels_from_env
from src.service.config import PortfolioConfig, Settings
from src.service.daily import run_daily, trade_portfolio_day
from src.service.store import Store
from tests.test_service import TICKERS, FakeMarket, after_close, synthetic_prices


class FakeChannel:
    def __init__(self, fail=False):
        self.sent, self.fail = [], fail

    def send(self, subject, text):
        if self.fail:
            raise ConnectionError("down")
        self.sent.append((subject, text))


@pytest.fixture
def store(tmp_path):
    return Store(f"sqlite:///{tmp_path / 'trading.db'}")


def test_urgent_goes_to_telegram_summary_by_email_and_either_covers_the_other(store):
    telegram, email = FakeChannel(), FakeChannel()
    both = Alerts(store, {"telegram": telegram, "email": email})
    both.send("urgent", "kill switch")
    both.send("summary", "daily run")
    assert [s for s, _ in telegram.sent] == ["kill switch"] and [s for s, _ in email.sent] == ["daily run"]
    both.send("test", "test")
    assert len(telegram.sent) == 2 and len(email.sent) == 2  # a test goes everywhere

    only_email = FakeChannel()
    Alerts(store, {"email": only_email}).send("urgent", "failed")
    assert only_email.sent == [("failed", "")]


def test_a_delivered_alert_is_not_repeated_but_a_failed_one_is_retried(store):
    broken = FakeChannel(fail=True)
    alerts = Alerts(store, {"telegram": broken})
    assert alerts.send("urgent", "run failed", key="run-failed:2026-11-25")["telegram"].startswith("failed")
    alerts.channels["telegram"] = working = FakeChannel()
    alerts.send("urgent", "run failed", key="run-failed:2026-11-25")
    alerts.send("urgent", "run failed", key="run-failed:2026-11-25")
    assert len(working.sent) == 1
    recent = store.recent_alerts()
    assert [a["delivered"] for a in recent] == [{"telegram": "sent"}, {"telegram": "failed: ConnectionError: down"}]


def test_no_channel_still_records_the_alert(store):
    assert Alerts(store, {}).send("urgent", "nobody listening") == {}
    assert store.recent_alerts()[0]["subject"] == "nobody listening"


def test_a_failed_run_alerts_once_and_still_raises(tmp_path):
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'trading.db'}", tickers=TICKERS)
    store = Store(settings.database_url)
    telegram = FakeChannel()
    alerts = Alerts(store, {"telegram": telegram})

    class DownMarket:
        def history(self, *args):
            raise ConnectionError("Yahoo is down")

    now = after_close(synthetic_prices(5).close.index[-1].date())
    for _ in range(2):
        with pytest.raises(ConnectionError):
            run_daily(store, settings, DownMarket(), now=now, alerts=alerts)
    assert len(telegram.sent) == 1 and "Yahoo is down" in telegram.sent[0][1]


def test_the_daily_run_sends_a_summary_and_flags_the_kill_switch(tmp_path):
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'trading.db'}", tickers=TICKERS, strategies=())
    store = Store(settings.database_url)
    store.create_portfolio("ew", PortfolioConfig("equal_weight", tickers=TICKERS))
    history = synthetic_prices(120, crash_at=100)
    telegram, email = FakeChannel(), FakeChannel()
    alerts = Alerts(store, {"telegram": telegram, "email": email})

    results = [trade_portfolio_day(store, "ew", history.up_to(day.date())) for day in history.close.index[60:110]]
    engaged = [r for r in results if any("kill switch" in n for n in r.notes)]
    assert len(engaged) == 1 and engaged[0].equity and engaged[0].day_return < 0
    alerts.after_run(results)
    assert any("needs attention" in s and "kill switch engaged" in t for s, t in telegram.sent)
    assert email.sent and "ew: equity $" in email.sent[0][1]

    market = FakeMarket(synthetic_prices(60))
    store.create_portfolio("calm", PortfolioConfig("equal_weight", tickers=TICKERS))
    before = len(email.sent)
    run_daily(store, settings, market, now=after_close(market.full.close.index[-1].date()), alerts=alerts)
    assert len(email.sent) == before + 1 and "calm" in email.sent[-1][1]


def test_channels_come_from_the_environment():
    assert channels_from_env({}) == {}
    found = channels_from_env({"TRADING_TELEGRAM_BOT_TOKEN": "t", "TRADING_TELEGRAM_CHAT_ID": "42",
                               "TRADING_SMTP_HOST": "smtp.example.com", "TRADING_SMTP_PORT": "",
                               "TRADING_SMTP_USER": "me@example.com", "TRADING_ALERT_EMAIL": "you@example.com"})
    assert found["telegram"] == Telegram("t", "42")
    assert found["email"].port == 587 and found["email"].sender == "me@example.com"


def test_telegram_and_email_send(monkeypatch):
    import smtplib

    import requests

    calls = {}

    class Response:
        status_code, text = 200, "ok"

    monkeypatch.setattr(requests, "post", lambda url, json, timeout: calls.update(url=url, json=json) or Response())
    Telegram("token", "42").send("Subject", "x" * 5000)
    assert calls["url"].endswith("/bottoken/sendMessage") and len(calls["json"]["text"]) == 4000

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            calls["smtp"] = (host, port)

        def starttls(self):
            calls["tls"] = True

        def login(self, user, password):
            calls["login"] = user

        def send_message(self, message):
            calls["subject"] = message["Subject"]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    Email("smtp.example.com", 587, "me", "pw", "you@example.com", "me@example.com").send("Daily run", "body")
    assert calls["smtp"] == ("smtp.example.com", 587) and calls["tls"] and calls["subject"] == "Daily run"


def test_alerts_api(tmp_path):
    from fastapi.testclient import TestClient

    from src.service.api import create_app

    settings = Settings(database_url=f"sqlite:///{tmp_path / 'trading.db'}", tickers=TICKERS, api_token="secret")
    store = Store(settings.database_url)
    auth = {"Authorization": "Bearer secret"}
    plain = TestClient(create_app(store, settings, research_root=str(tmp_path), ui_dir=str(tmp_path)))
    assert plain.get("/api/alerts").json()["channels"] == {"telegram": False, "email": False}
    assert plain.post("/api/alerts/test", headers=auth).status_code == 409

    telegram = FakeChannel()
    app = create_app(store, settings, research_root=str(tmp_path), ui_dir=str(tmp_path),
                     alerts=Alerts(store, {"telegram": telegram}))
    client = TestClient(app)
    assert client.post("/api/alerts/test").status_code == 401
    assert client.post("/api/alerts/test", headers=auth).json() == {"telegram": "sent"}
    assert client.get("/api/alerts").json()["recent"][0]["level"] == "test"
