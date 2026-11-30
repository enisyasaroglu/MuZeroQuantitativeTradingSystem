"""
Daily trading inside the API server, so `serve` alone paper-trades.

A background thread wakes every minute, reads the Settings page
(AppSettings), and when automatic trading is on and `check_minutes` have
passed since the last check, runs the daily trade (daily.run_daily). The
same run can be started from the dashboard ("Run now"). One run at a time:
a run that is already going is never started twice.

run_daily is idempotent and never trades an unfinished session, so
checking often is safe. In Docker, the separate `scheduler` container does
the same job; leave automatic trading off there so only one process
trades.
"""

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Callable, Optional

from src.service.daily import run_daily

log = logging.getLogger("trading.autotrader")
TICK_SECONDS = 60


class AutoTrader:
    def __init__(self, store, settings, market_data, rates: Optional[Callable] = None, alpaca=None,
                 clock: Callable[[], float] = time.monotonic, alerts=None):
        self.store, self.settings, self.market_data = store, settings, market_data
        self.rates, self.alpaca, self.clock, self.alerts = rates, alpaca, clock, alerts
        self._run_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_check: Optional[float] = None
        self.status = {"running": False, "last_check": None, "last_results": [], "last_error": None}

    def run_once(self) -> list:
        """Trade the latest finished session now; raises RuntimeError if a run is already going."""
        if not self._run_lock.acquire(blocking=False):
            raise RuntimeError("a daily run is already in progress")
        try:
            self.status["running"] = True
            self._last_check = self.clock()
            try:
                results = run_daily(self.store, self.settings, self.market_data, rates=self.rates,
                                    alpaca=self.alpaca, alerts=self.alerts)
            except Exception as exc:  # data source down, database error: report and retry next time
                log.exception("daily run failed")
                self.status.update(last_error=f"{type(exc).__name__}: {exc}", last_results=[])
                raise
            self.status.update(last_error=None, last_results=[r.__dict__ for r in results])
            return results
        finally:
            self.status.update(running=False, last_check=datetime.now(timezone.utc).isoformat(timespec="seconds"))
            self._run_lock.release()

    def due(self) -> bool:
        values = self.store.app_settings()
        if not values.auto_trading:
            return False
        return self._last_check is None or self.clock() - self._last_check >= values.check_minutes * 60

    def tick(self):
        """One wake-up of the background thread."""
        try:
            if self.due():
                self.run_once()
        except Exception:
            pass  # already logged and in status; the next tick tries again

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="autotrader", daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()

    def _loop(self):
        log.info("automatic trading thread started")
        while not self._stop.is_set():
            self.tick()
            self._stop.wait(TICK_SECONDS)
