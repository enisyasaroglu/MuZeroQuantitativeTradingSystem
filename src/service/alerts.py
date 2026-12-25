"""
Alerts: tell someone when the daily run needs attention.

Two channels, each optional, both configured by environment variables:

    Telegram   TRADING_TELEGRAM_BOT_TOKEN, TRADING_TELEGRAM_CHAT_ID
    Email      TRADING_SMTP_HOST, TRADING_SMTP_PORT (587), TRADING_SMTP_USER,
               TRADING_SMTP_PASSWORD, TRADING_ALERT_EMAIL (to), TRADING_ALERT_EMAIL_FROM

Urgent alerts (a run or portfolio failed, the kill switch engaged, the daily
loss limit froze trading, Alpaca refused orders or its account differs from
the ledger) go to Telegram; the summary after each run that traded goes by
email. With only one channel set up, everything goes there.

Every alert is recorded in the `alerts` table. An urgent alert has a key
(what happened, which portfolio, which session) and is not sent again once
delivered, so a scheduler checking every few minutes does not repeat it.
Sending never raises: a broken channel must not stop trading.
"""

import logging
import os
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Dict, List, Optional

log = logging.getLogger("trading.alerts")
TELEGRAM_LIMIT = 4000  # Telegram refuses messages over 4096 characters
TIMEOUT = 15


@dataclass(frozen=True)
class Telegram:
    token: str
    chat_id: str

    def send(self, subject: str, text: str):
        import requests

        body = f"{subject}\n\n{text}" if text else subject
        response = requests.post(f"https://api.telegram.org/bot{self.token}/sendMessage",
                                 json={"chat_id": self.chat_id, "text": body[:TELEGRAM_LIMIT],
                                       "disable_web_page_preview": True}, timeout=TIMEOUT)
        if response.status_code != 200:
            # The token is part of the URL: report the status only, never the request.
            raise RuntimeError(f"Telegram answered {response.status_code}: {response.text[:200]}")


@dataclass(frozen=True)
class Email:
    host: str
    port: int
    user: str
    password: str
    to: str
    sender: str

    def send(self, subject: str, text: str):
        message = EmailMessage()
        message["Subject"], message["From"], message["To"] = subject, self.sender, self.to
        message.set_content(text or subject)
        if self.port == 465:
            server = smtplib.SMTP_SSL(self.host, self.port, timeout=TIMEOUT)
        else:
            server = smtplib.SMTP(self.host, self.port, timeout=TIMEOUT)
            server.starttls()
        with server:
            if self.user:
                server.login(self.user, self.password)
            server.send_message(message)


def channels_from_env(env=os.environ) -> Dict[str, object]:
    channels = {}
    if env.get("TRADING_TELEGRAM_BOT_TOKEN") and env.get("TRADING_TELEGRAM_CHAT_ID"):
        channels["telegram"] = Telegram(env["TRADING_TELEGRAM_BOT_TOKEN"], env["TRADING_TELEGRAM_CHAT_ID"])
    if env.get("TRADING_SMTP_HOST") and env.get("TRADING_ALERT_EMAIL"):
        user = env.get("TRADING_SMTP_USER", "")
        channels["email"] = Email(env["TRADING_SMTP_HOST"], int(env.get("TRADING_SMTP_PORT") or "587"), user,
                                  env.get("TRADING_SMTP_PASSWORD", ""), env["TRADING_ALERT_EMAIL"],
                                  env.get("TRADING_ALERT_EMAIL_FROM") or user or env["TRADING_ALERT_EMAIL"])
    return channels


ROUTES = {"urgent": ("telegram", "email"), "summary": ("email", "telegram"), "test": ("telegram", "email")}


class Alerts:
    def __init__(self, store, channels: Dict[str, object]):
        self.store, self.channels = store, channels

    @classmethod
    def from_env(cls, store) -> "Alerts":
        return cls(store, channels_from_env())

    def status(self) -> dict:
        return {"channels": {name: name in self.channels for name in ("telegram", "email")},
                "recent": self.store.recent_alerts(30)}

    def send(self, level: str, subject: str, text: str = "", key: Optional[str] = None) -> Dict[str, str]:
        """Deliver by the level's route; returns {channel: "sent" or the error}. A test goes to
        every channel; others to the first configured one on their route."""
        if key and self.store.alert_delivered(key):
            return {}
        names = [n for n in ROUTES[level] if n in self.channels]
        if level != "test":
            names = names[:1]
        delivered = {}
        for name in names:
            try:
                self.channels[name].send(subject, text)
                delivered[name] = "sent"
            except Exception as exc:
                log.warning("alert by %s failed: %s", name, exc)
                delivered[name] = f"failed: {type(exc).__name__}: {exc}"[:300]
        if not names:
            log.info("alert (no channel configured): %s", subject)
        self.store.record_alert(level, key, subject, text, delivered)
        return delivered

    # ----- what the daily run reports -----

    def run_failed(self, session: str, exc: Exception):
        self.send("urgent", f"Daily run failed for {session}",
                  f"{type(exc).__name__}: {exc}\n\nNo portfolio was traded. The next check tries again.",
                  key=f"run-failed:{session}")

    def after_run(self, results: List) -> None:
        for r in results:
            if r.status == "failed":
                self.send("urgent", f"{r.portfolio_id} failed on {r.date}", r.message,
                          key=f"failed:{r.portfolio_id}:{r.date}")
            elif r.notes:
                self.send("urgent", f"{r.portfolio_id} on {r.date}: needs attention", "\n".join(r.notes),
                          key=f"notes:{r.portfolio_id}:{r.date}")
        done = [r for r in results if r.status in ("completed", "failed")]
        if done:
            newest = max(r.date for r in done)
            today = [r for r in done if r.date == newest]
            missed = sorted({r.date for r in done} - {newest})
            text = summary_text(today)
            if missed:
                text = f"Also filled in days missed while the service was off: {', '.join(missed)}\n\n{text}"
            self.send("summary", f"Daily run {newest}: {sum(r.status == 'completed' for r in today)} traded, "
                                 f"{sum(r.status == 'failed' for r in today)} failed", text)


def summary_text(results: List) -> str:
    lines = []
    for r in results:
        if r.status == "completed":
            change = "" if r.day_return is None else f" ({r.day_return:+.2%})"
            equity = "" if r.equity is None else f"equity ${r.equity:,.0f}{change}, "
            lines.append(f"{r.portfolio_id}: {equity}{r.message}")
            lines += [f"  ! {note}" for note in r.notes]
        else:
            lines.append(f"{r.portfolio_id}: FAILED, {r.message}")
    return "\n".join(lines) + "\n\nPaper trading only; research output, not investment advice."
