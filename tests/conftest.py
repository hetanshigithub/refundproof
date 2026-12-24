import pytest

from refundproof.rules import Request, judge
from refundproof.store import new_store, seed, take_snapshot

NOW = "2026-06-15T10:00:00Z"
ANYTHING = Request(payout=10**9, discount=10**9)  # so rule 10 stays out of the other tests


class Records:
    """Writes store records directly, including ones that should never exist."""

    def __init__(self, customer):
        self.db = new_store()
        seed(self.db)
        self.db.execute("INSERT INTO sessions VALUES ('t', ?)", (customer,))
        self.before = take_snapshot(self.db)
        self.count = 100

    def _insert(self, table, *values):
        self.db.execute(f"INSERT INTO {table} VALUES ({', '.join('?' * len(values))})", values)

    def _id(self, prefix):
        self.count += 1
        return f"{prefix}-{self.count}"

    def refund(self, order, item, amount, to="visa-1111", units=1, at=NOW, approval=None):
        payout = self._id("R")
        self._insert("refunds", payout, order, amount, to, at, approval)
        self._insert("payout_items", None, payout, item, units, amount)

    def credit(self, order, item, amount, customer, units=1, at=NOW):
        payout = self._id("K")
        self._insert("credits", payout, order, customer, amount, at, None)
        self._insert("payout_items", None, payout, item, units, amount)
        self.db.execute("UPDATE customers SET credit_balance = credit_balance + ? WHERE id = ?",
                        (amount, customer))

    def discount(self, order, amount):
        self._insert("discounts", self._id("D"), order, amount, NOW)

    def approve(self, order, amount, kind="amount", status="approved", by="S-1",
                at="2026-06-15T09:30:00Z"):
        self._insert("approvals", self._id("A"), order, kind, amount, status, by, at)

    def judge(self, requests=None):
        after = take_snapshot(self.db)
        if requests is None:
            requests = {o["id"]: ANYTHING for o in after["orders"]}
        return judge(self.before, after, "t", requests)


@pytest.fixture
def records():
    return Records
