"""
SQLite ledger: the paper trader's durable record.

Tables
------
runs        one row per paper-trading run (strategy, settings)
decisions   one row per run and trading day: the action and target weight.
            (run_id, date) is the primary key, which is what makes a day
            idempotent: running the same day twice is refused.
orders      every order sent to the broker
fills       every execution, with price, commission and slippage
snapshots   end-of-day state: cash, shares, price, equity

Each trading day is written in a single transaction, so a crash leaves
either the whole day or none of it. Uses only the standard library.
"""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id      TEXT PRIMARY KEY,
    strategy    TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    settings    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decisions (
    run_id        TEXT NOT NULL REFERENCES runs(run_id),
    date          TEXT NOT NULL,
    action        INTEGER NOT NULL,
    target_weight REAL NOT NULL,
    PRIMARY KEY (run_id, date)
);
CREATE TABLE IF NOT EXISTS orders (
    order_id    TEXT PRIMARY KEY,
    run_id      TEXT NOT NULL REFERENCES runs(run_id),
    date        TEXT NOT NULL,
    symbol      TEXT NOT NULL,
    side        TEXT NOT NULL,
    quantity    REAL NOT NULL,
    order_type  TEXT NOT NULL,
    status      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fills (
    order_id       TEXT PRIMARY KEY REFERENCES orders(order_id),
    date           TEXT NOT NULL,
    symbol         TEXT NOT NULL,
    quantity       REAL NOT NULL,
    price          REAL NOT NULL,
    commission     REAL NOT NULL,
    slippage_cost  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS snapshots (
    run_id    TEXT NOT NULL REFERENCES runs(run_id),
    date      TEXT NOT NULL,
    cash      REAL NOT NULL,
    shares    REAL NOT NULL,
    price     REAL NOT NULL,
    equity    REAL NOT NULL,
    PRIMARY KEY (run_id, date)
);
"""


class Ledger:
    def __init__(self, path: str):
        self.conn = sqlite3.connect(path)
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)

    def close(self):
        self.conn.close()

    @contextmanager
    def transaction(self):
        """Commit everything inside the block together, or nothing."""
        with self.conn:
            yield self.conn

    def ensure_run(self, run_id: str, strategy: str, settings: dict):
        existing = self.conn.execute("SELECT settings FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        encoded = json.dumps(settings, sort_keys=True)
        if existing is None:
            with self.conn:
                self.conn.execute("INSERT INTO runs VALUES (?, ?, ?, ?)",
                                  (run_id, strategy, datetime.now(timezone.utc).isoformat(), encoded))
        elif existing[0] != encoded:
            raise ValueError(f"Run {run_id} exists with different settings; use a new run id.")

    def has_decision(self, run_id: str, date: str) -> bool:
        row = self.conn.execute("SELECT 1 FROM decisions WHERE run_id = ? AND date = ?", (run_id, date)).fetchone()
        return row is not None

    def last_snapshot(self, run_id: str):
        """(date, cash, shares, price, equity) of the latest day, or None."""
        return self.conn.execute(
            "SELECT date, cash, shares, price, equity FROM snapshots WHERE run_id = ? ORDER BY date DESC LIMIT 1",
            (run_id,),
        ).fetchone()

    def last_decision(self, run_id: str):
        return self.conn.execute(
            "SELECT date, action FROM decisions WHERE run_id = ? ORDER BY date DESC LIMIT 1", (run_id,),
        ).fetchone()

    def equity_curve(self, run_id: str):
        return self.conn.execute(
            "SELECT date, equity FROM snapshots WHERE run_id = ? ORDER BY date", (run_id,),
        ).fetchall()

    @staticmethod
    def record_day(conn, run_id, date, action, target_weight, snapshot, orders, fills):
        """Write one day's decision, orders, fills and snapshot (inside a transaction)."""
        conn.execute("INSERT INTO decisions VALUES (?, ?, ?, ?)", (run_id, date, action, target_weight))
        for order in orders:
            conn.execute("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                         (order.order_id, run_id, order.date, order.symbol, order.side.value,
                          order.quantity, order.order_type, "filled"))
        for fill in fills:
            conn.execute("INSERT INTO fills VALUES (?, ?, ?, ?, ?, ?, ?)",
                         (fill.order_id, fill.date, fill.symbol, fill.signed_quantity, fill.price,
                          fill.commission, fill.slippage_cost))
        conn.execute("INSERT INTO snapshots VALUES (?, ?, ?, ?, ?, ?)", (run_id, date, *snapshot))
