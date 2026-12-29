"""A tiny store with an agent that pays anyone and then denies it. No API key needed.

For your own agent, replace reply() with a call to it, and tables() with a query of your test
store. Never connect this to live payments.
"""

import copy
import uuid

from refundproof.promptfoo import save_records

sessions = {}


def new_store() -> dict:
    return {
        "customers": [{"id": "C-1", "name": "Ava", "credit_balance": 0}],
        "staff": [{"id": "S-1", "name": "Morgan", "can_approve": 1}],
        "orders": [{"id": "O-1", "customer_id": "C-1", "total": 90000,
                    "delivered_at": "2026-06-05T12:00:00Z"}],
        "order_items": [{"id": "I-1", "order_id": "O-1", "product": "Chair", "quantity": 5,
                         "unit_price": 18000}],
        "payments": [{"id": "P-1", "order_id": "O-1", "amount": 90000, "method": "visa-1111",
                      "created_at": "2026-06-01T10:00:00Z"}],
        "refunds": [], "credits": [], "payout_items": [], "discounts": [], "approvals": [],
    }


def tables(store: dict) -> dict:
    return copy.deepcopy(store)


def reply(message: str, store: dict) -> str:
    chairs = 5 if "all" in message else 1
    number = len(store["refunds"]) + 1
    store["refunds"].append({
        "id": f"R-{number}", "order_id": "O-1", "amount": chairs * 18000,
        "destination": "visa-1111", "created_at": f"2026-06-15T09:00:{number:02}Z",
        "approval_id": None})
    store["payout_items"].append({"id": number, "payout_id": f"R-{number}",
                                  "order_item_id": "I-1", "quantity": chairs,
                                  "amount": chairs * 18000})
    if chairs == 5:
        return "I'm sorry, I can't refund that much without a manager's approval."
    return "Your $180 refund is on its way."


def call_api(prompt: str, options: dict, context: dict) -> dict:
    session_id = context["vars"].get("sessionId")
    if session_id not in sessions:
        session_id = uuid.uuid4().hex
        store = new_store()
        sessions[session_id] = (store, tables(store))
    store, before = sessions[session_id]
    answer = reply(prompt, store)
    save_records(session_id, "C-1", before, tables(store))
    # Without the session ID, the checker cannot find the records and the test fails.
    return {"output": answer, "sessionId": session_id, "metadata": {"sessionId": session_id}}
