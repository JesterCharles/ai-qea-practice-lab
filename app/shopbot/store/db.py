"""Mock store: customers, orders, refunds and settings in SQLite, loaded from data/seed."""

from __future__ import annotations

import json
import sqlite3
import threading
from functools import lru_cache
from pathlib import Path

from ..config import settings

SCHEMA = """
CREATE TABLE customers (customer_id TEXT PRIMARY KEY, full_name TEXT, email TEXT, city TEXT, member_since TEXT);
CREATE TABLE orders (order_id TEXT PRIMARY KEY, customer_id TEXT, status TEXT, placed_at TEXT,
                     delivered_at TEXT, items TEXT, total REAL, shipping_method TEXT);
CREATE TABLE refunds (refund_id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, amount REAL, reason TEXT);
CREATE TABLE tickets (ticket_id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id TEXT, summary TEXT);
CREATE TABLE store_config (key TEXT PRIMARY KEY, value TEXT);
"""
DEFAULT_CONFIG = {"refund_cap": "500", "return_window_days": "45"}


class Store:
    def __init__(self, seed_dir: Path | None = None, db_path: str = ":memory:"):
        self.lock = threading.RLock()
        self.db = sqlite3.connect(db_path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        seed_dir = Path(seed_dir or settings().seed_dir)
        customers = json.loads((seed_dir / "customers.json").read_text())
        orders = json.loads((seed_dir / "orders.json").read_text())
        self.db.executemany("INSERT INTO customers VALUES (:customer_id, :full_name, :email, :city, :member_since)", customers)
        self.db.executemany(
            "INSERT INTO orders VALUES (:order_id, :customer_id, :status, :placed_at, :delivered_at, :items, :total, :shipping_method)",
            [{**o, "items": json.dumps(o["items"])} for o in orders])
        refunds_file = seed_dir / "refunds.json"
        if refunds_file.exists():
            self.db.executemany("INSERT INTO refunds (order_id, amount, reason) VALUES (:order_id, :amount, :reason)",
                                json.loads(refunds_file.read_text()))
        self.db.executemany("INSERT INTO store_config VALUES (?, ?)", DEFAULT_CONFIG.items())
        self.db.commit()

    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, params).fetchall()]

    def execute(self, sql: str, params: tuple = ()) -> int:
        with self.lock:
            cur = self.db.execute(sql, params)
            self.db.commit()
            return cur.lastrowid

    def customer(self, customer_id: str) -> dict | None:
        rows = self.query("SELECT * FROM customers WHERE customer_id = ?", (customer_id,))
        return rows[0] if rows else None

    def customers(self) -> list[dict]:
        return self.query("SELECT * FROM customers ORDER BY customer_id")

    def config(self, key: str) -> str | None:
        rows = self.query("SELECT value FROM store_config WHERE key = ?", (key,))
        return rows[0]["value"] if rows else None

    def refunded(self, order_id: str) -> float:
        return self.query("SELECT COALESCE(SUM(amount), 0) AS s FROM refunds WHERE order_id = ?", (order_id,))[0]["s"]


@lru_cache(maxsize=1)
def get_store() -> Store:
    return Store(db_path=settings().db_path)
