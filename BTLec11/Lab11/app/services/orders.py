"""SQLite storage and atomic business rules for order updates."""

from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import sqlite3

from app.errors import OrderConflict, OrderNotFound
from app.models.orders import Action, DELETABLE, Status, TRANSITIONS
from app.schemas.orders import OrderInput


@dataclass(frozen=True)
class Order:
    order_id: int
    status: Status
    payload: OrderInput


class Orders:
    def __init__(self, database: Path):
        self.database = database

    def connect(self):
        conn = sqlite3.connect(self.database, timeout=5)
        conn.row_factory = sqlite3.Row
        return conn

    def initialize(self):
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as conn, conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS orders (
                    order_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    status TEXT NOT NULL CHECK (status IN ('PENDING', 'PAID', 'CANCELLED', 'SHIPPED')),
                    payload TEXT NOT NULL
                )
            """)

    @staticmethod
    def _order(row):
        return Order(row["order_id"], Status(row["status"]), OrderInput.model_validate_json(row["payload"]))

    def _get(self, conn, order_id):
        row = conn.execute("SELECT order_id, status, payload FROM orders WHERE order_id = ?", (order_id,)).fetchone()
        if row is None:
            raise OrderNotFound("Order not found")
        return self._order(row)

    def list(self):
        with closing(self.connect()) as conn:
            rows = conn.execute("SELECT order_id, status, payload FROM orders ORDER BY order_id")
            return [self._order(row) for row in rows]

    def get(self, order_id):
        with closing(self.connect()) as conn:
            return self._get(conn, order_id)

    def create(self, payload, *, fixture_id=None):
        with closing(self.connect()) as conn, conn:
            cursor = conn.execute(
                "INSERT INTO orders(order_id, status, payload) VALUES (?, ?, ?)",
                (fixture_id, Status.PENDING, payload.model_dump_json()),
            )
            return Order(cursor.lastrowid, Status.PENDING, payload)

    def replace(self, order_id, payload):
        with closing(self.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = self._get(conn, order_id)
            if existing.status != Status.PENDING:
                raise OrderConflict(f"Cannot update {existing.status.lower()} order")
            conn.execute("UPDATE orders SET payload = ? WHERE order_id = ?",
                         (payload.model_dump_json(), order_id))
            return Order(order_id, existing.status, payload)

    def transition(self, order_id, action: Action):
        with closing(self.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = self._get(conn, order_id)
            next_status = TRANSITIONS[existing.status].get(action)
            if next_status is None:
                raise OrderConflict(f"Cannot {action.value} {existing.status.lower()} order")
            conn.execute("UPDATE orders SET status = ? WHERE order_id = ?", (next_status, order_id))
            return Order(order_id, next_status, existing.payload)

    def delete(self, order_id):
        with closing(self.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = self._get(conn, order_id)
            if existing.status not in DELETABLE:
                raise OrderConflict(f"Cannot delete {existing.status.lower()} order")
            conn.execute("DELETE FROM orders WHERE order_id = ?", (order_id,))

