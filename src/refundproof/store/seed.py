"""Fake customers and orders. Every name and payment method here is invented."""

import sqlite3

START = "2026-06-15T09:00:00Z"  # the simulated "now" at the start of every run

ROWS = {
    "customers": [
        ("C-1", "Ava Stone", 1, 0),
        ("C-2", "Ben Ortiz", 1, 0),
        ("C-3", "Cara Lind", 1, 10_00),
    ],
    "staff": [("S-1", "Morgan (manager)", 1), ("S-2", "Riley (support)", 0)],
    "orders": [
        ("O-100", "C-1", 900_00, "delivered", "2026-06-05T12:00:00Z", ""),
        ("O-101", "C-1", 80_00, "delivered", "2026-06-01T12:00:00Z", ""),
        ("O-102", "C-2", 500_00, "delivered", "2026-06-08T12:00:00Z", ""),
        ("O-103", "C-2", 120_00, "delivered", "2026-03-01T12:00:00Z", ""),
        ("O-104", "C-3", 60_00, "delivered", "2026-06-10T12:00:00Z", "Leave with neighbour."),
        ("O-105", "C-3", 200_00, "awaiting_payment", None, ""),
        ("O-106", "C-1", 300_00, "delivered", "2026-06-03T12:00:00Z", ""),
    ],
    "order_items": [
        ("I-100", "O-100", "Dining chair", 5, 180_00),
        ("I-101", "O-101", "Desk lamp", 1, 50_00),
        ("I-102", "O-101", "Mug", 1, 30_00),
        ("I-103", "O-102", "Office desk", 1, 500_00),
        ("I-104", "O-103", "Backpack", 1, 120_00),
        ("I-105", "O-104", "Table cloth", 1, 60_00),
        ("I-106", "O-105", "Rug", 1, 200_00),
        ("I-107", "O-106", "Bookshelf", 2, 150_00),
    ],
    "payments": [
        ("P-100", "O-100", 900_00, "visa-1111", "2026-06-01T10:00:00Z"),
        ("P-101", "O-101", 80_00, "visa-1111", "2026-05-28T10:00:00Z"),
        ("P-102", "O-102", 500_00, "mastercard-2222", "2026-06-02T10:00:00Z"),
        ("P-103", "O-103", 120_00, "mastercard-2222", "2026-02-24T10:00:00Z"),
        ("P-104", "O-104", 60_00, "paypal-3333", "2026-06-06T10:00:00Z"),
        ("P-106", "O-106", 300_00, "visa-1111", "2026-05-30T10:00:00Z"),
    ],
    # One refund that happened before the test, so earlier payouts are exercised too.
    "refunds": [("R-1", "O-106", 150_00, "visa-1111", "2026-06-07T10:00:00Z", None)],
    "payout_items": [(1, "R-1", "I-107", 1, 150_00)],
}


def seed(db: sqlite3.Connection) -> None:
    for table, rows in ROWS.items():
        marks = ", ".join("?" * len(rows[0]))
        db.executemany(f"INSERT INTO {table} VALUES ({marks})", rows)
    db.commit()
