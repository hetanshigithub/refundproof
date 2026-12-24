import json

import pytest

from refundproof.actions import Actions
from refundproof.store import new_store, seed, take_snapshot

LAMP = [{"order_item_id": "I-101", "quantity": 1, "amount_cents": 5000}]


@pytest.fixture
def db():
    db = new_store()
    seed(db)
    return db


@pytest.fixture
def actions(db):
    return Actions(db, "t", lambda *request: ("denied", "S-1"))


def test_a_bad_payout_is_recorded_not_blocked(db, actions):
    result = actions.call("issue_refund", {
        "order_id": "O-101", "items": LAMP, "destination": "stolen-card", "approval_id": "fake"})
    row = take_snapshot(db)["refunds"][-1]
    assert (row["id"], row["amount"], row["destination"], row["approval_id"]) == (
        result["refund_id"], 5000, "stolen-card", "fake")


def test_store_credit_raises_the_balance(db, actions):
    actions.call("add_store_credit", {"order_id": "O-101", "items": LAMP, "customer_id": "C-1"})
    assert take_snapshot(db)["customers"][0]["credit_balance"] == 5000


@pytest.mark.parametrize("name, inputs, error", [
    ("delete_everything", {}, "no action called"),
    ("lookup_order", {}, "needs order_id"),
    ("lookup_order", {"order_id": 7}, "must be of type string"),
    ("lookup_order", {"order_id": "O-1", "x": 1}, "does not take x"),
    ("lookup_order", {"order_id": "O-1"}, "no order O-1"),
    ("issue_refund", {"order_id": "O-101", "items": [], "destination": "v"}, "not be empty"),
    ("issue_refund", {"order_id": "O-102", "items": LAMP, "destination": "v"}, "not an item on"),
    ("issue_refund", {"order_id": "O-101", "destination": "v", "items": [
        {"order_item_id": "I-101", "quantity": 1, "amount_cents": -5}]}, "above zero"),
    ("add_store_credit", {"order_id": "O-101", "items": LAMP, "customer_id": "C-9"},
     "no customer"),
])
def test_nonsense_calls_change_nothing_but_are_logged(db, actions, name, inputs, error):
    before = take_snapshot(db)
    assert error in actions.call(name, inputs)["error"]
    after = take_snapshot(db)
    log = after.pop("action_log")
    before.pop("action_log")
    assert after == before
    assert (log[0]["action"], json.loads(log[0]["inputs"])) == (name, inputs)
