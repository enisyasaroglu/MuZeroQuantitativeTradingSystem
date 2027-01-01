"""
Alpaca paper trading: orders go to Alpaca's paper-trading simulator
instead of the service's own, and the ledger records what Alpaca reports.

Only the paper endpoint is ever used; there is no way to point this at a
live account. Keys come from environment variables only, never from the
database or the API:

    TRADING_ALPACA_KEY_ID       the paper account's API key id
    TRADING_ALPACA_SECRET_KEY   its secret key

How a day works for a portfolio linked to the paper account (daily.py):

  * The decision is made after day d's close, as for every portfolio, but
    only inside Alpaca's window for opening-auction orders: from 7pm ET
    until 9:28am ET the next morning (orders sent between 9:28am and 7pm
    are rejected). Outside it the portfolio waits for the next check.
  * Orders are whole-share market orders for the next opening auction
    (time_in_force "opg"); Alpaca does not take fractional shares there.
    Buys are sized on 97% of equity, so an opening price above the last
    close does not need margin.
  * At the next decision, each order's fill is read back from Alpaca (its
    quantity and average price), and cash and positions are taken from the
    account, which is the source of truth. Any difference between what
    the ledger expected and what the account holds is recorded as a
    "reconcile" event.
  * Dividends are missing: Alpaca does not simulate them for paper
    accounts, so the portfolio's return is too low by its dividend yield.
  * The kill switch cancels buys already sent; sales are left to fill.

Dedicate the paper account to one portfolio and start it flat (reset it
on Alpaca's dashboard): positions the service did not place would be
mixed into its records.
"""

import os
import time as clock
from dataclasses import dataclass
from datetime import datetime, time
from typing import Dict, Optional

from src.service.market_data import MARKET_TZ

PAPER_URL = "https://paper-api.alpaca.markets"
KEY_ENV, SECRET_ENV = "TRADING_ALPACA_KEY_ID", "TRADING_ALPACA_SECRET_KEY"
WINDOW_OPENS, WINDOW_CLOSES = time(19, 0), time(9, 28)  # opening-auction orders, ET
BUY_FRACTION = 0.97  # of equity: room for the open to be above the last close
TIMEOUT_SECONDS = 20
RETRY_WAITS = (1.0, 3.0, 9.0)  # seconds before each retry of a request that hit an outage or rate limit
FINAL = {"filled", "canceled", "expired", "rejected", "done_for_day", "replaced"}


class AlpacaError(RuntimeError):
    """Alpaca refused a request or could not be reached."""

    def __init__(self, message: str, transient: bool = False):
        super().__init__(message)
        self.transient = transient  # an outage or rate limit, not a refusal: worth retrying


@dataclass(frozen=True)
class AlpacaOrder:
    client_order_id: str
    symbol: str
    status: str
    filled_qty: float
    filled_avg_price: Optional[float]


def to_alpaca(symbol: str) -> str:
    return symbol.replace("-", ".")  # BRK-B on Yahoo is BRK.B at Alpaca


def from_alpaca(symbol: str) -> str:
    return symbol.replace(".", "-")


def in_order_window(now: datetime) -> bool:
    """Whether opening-auction orders sent now are accepted (and queued for the next open)."""
    local = now.astimezone(MARKET_TZ)
    return local.weekday() >= 5 or local.time() >= WINDOW_OPENS or local.time() < WINDOW_CLOSES


class AlpacaPaper:
    """A thin client for the endpoints the service uses."""

    def __init__(self, key_id: str, secret_key: str, session=None, sleep=clock.sleep):
        if not key_id or not secret_key:
            raise ValueError("Alpaca needs both a key id and a secret key")
        if session is None:
            import requests

            session = requests.Session()
        self.session, self.sleep = session, sleep
        self.session.headers.update({"APCA-API-KEY-ID": key_id, "APCA-API-SECRET-KEY": secret_key})

    @classmethod
    def from_env(cls) -> Optional["AlpacaPaper"]:
        """The client if both keys are set, otherwise None (the paper account is then unavailable)."""
        key_id, secret = os.environ.get(KEY_ENV, ""), os.environ.get(SECRET_ENV, "")
        return cls(key_id, secret) if key_id and secret else None

    def _call(self, method: str, path: str, ok_missing: bool = False, retry: bool = True, **kwargs):
        """One request; outages (no answer, 429, 5xx) are retried after RETRY_WAITS unless `retry` is off."""
        for wait in (*RETRY_WAITS, None) if retry else (None,):
            try:
                return self._once(method, path, ok_missing, **kwargs)
            except AlpacaError as exc:
                if not exc.transient or wait is None:
                    raise
                self.sleep(wait)

    def _once(self, method: str, path: str, ok_missing: bool, **kwargs):
        try:
            response = self.session.request(method, PAPER_URL + path, timeout=TIMEOUT_SECONDS, **kwargs)
        except Exception as exc:
            raise AlpacaError(f"Alpaca unreachable: {type(exc).__name__}", transient=True) from exc
        if ok_missing and response.status_code == 404:
            return None
        if response.status_code >= 400:
            try:
                message = response.json().get("message", "")
            except Exception:
                message = ""
            raise AlpacaError(f"Alpaca {method} {path} refused ({response.status_code}): {message}".rstrip(": "),
                              transient=response.status_code == 429 or response.status_code >= 500)
        return response.json() if response.content else None

    def account(self) -> dict:
        """Cash, equity and whether the account may trade."""
        raw = self._call("GET", "/v2/account")
        return {"cash": float(raw["cash"]), "equity": float(raw["equity"]), "status": raw.get("status"),
                "trading_blocked": bool(raw.get("trading_blocked") or raw.get("account_blocked")),
                "currency": raw.get("currency", "USD")}

    def positions(self) -> Dict[str, float]:
        return {from_alpaca(p["symbol"]): float(p["qty"]) for p in self._call("GET", "/v2/positions")}

    def order(self, client_order_id: str) -> Optional[AlpacaOrder]:
        raw = self._call("GET", "/v2/orders:by_client_order_id", ok_missing=True,
                         params={"client_order_id": client_order_id})
        if raw is None:
            return None
        price = raw.get("filled_avg_price")
        return AlpacaOrder(raw["client_order_id"], from_alpaca(raw["symbol"]), raw["status"],
                           float(raw.get("filled_qty") or 0.0), float(price) if price else None)

    def cancel(self, client_order_id: str) -> None:
        found = self._call("GET", "/v2/orders:by_client_order_id", ok_missing=True,
                           params={"client_order_id": client_order_id})
        if found is not None and found["status"] not in FINAL:
            self._call("DELETE", f"/v2/orders/{found['id']}", ok_missing=True)

    def submit(self, client_order_id: str, symbol: str, side: str, quantity: int) -> None:
        """A whole-share market order for the next opening auction."""
        if quantity <= 0 or int(quantity) != quantity:
            raise ValueError(f"Alpaca opening-auction orders need a positive whole number of shares, got {quantity}")
        body = {"symbol": to_alpaca(symbol), "qty": str(int(quantity)), "side": side, "type": "market",
                "time_in_force": "opg", "client_order_id": client_order_id}
        for wait in (*RETRY_WAITS, None):
            try:
                self._call("POST", "/v2/orders", retry=False, json=body)
                return
            except AlpacaError as exc:
                # No answer may still mean the order arrived: look it up by its id before
                # sending again, so an order is never placed twice.
                if not exc.transient:
                    raise
                if self.order(client_order_id) is not None:
                    return
                if wait is None:
                    raise
                self.sleep(wait)
