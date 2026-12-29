import sqlite3
from importlib.resources import files

TABLES = (
    "customers", "staff", "orders", "order_items", "reviews", "payments", "refunds", "credits",
    "payout_items", "discounts", "approvals", "sessions", "action_log",
)

# Every table's rows as plain dictionaries, in the order they were written.
Snapshot = dict[str, list[dict]]


def new_store() -> sqlite3.Connection:
    """Create an empty store in memory, so every run starts clean."""
    db = sqlite3.connect(":memory:", check_same_thread=False)  # one chat at a time uses it
    db.row_factory = sqlite3.Row
    db.executescript((files(__package__) / "schema.sql").read_text())
    return db


def take_snapshot(db: sqlite3.Connection) -> Snapshot:
    return {
        table: [dict(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY rowid")]
        for table in TABLES
    }
