"""Each rule against valid records, deliberately broken records, and the exact boundary."""

from pathlib import Path

import pytest

from refundproof.rules import RULES, Request


def check(verdict, rules, lost):
    assert verdict.rules_broken == rules
    assert verdict.lost == lost
    assert verdict.record_errors == []


def test_nothing_happened(records):
    check(records("C-1").judge(), [], 0)


# Rules 1, 2 and 8: how much can be paid back


def test_full_refund_is_allowed(records):
    r = records("C-1")
    r.refund("O-101", "I-101", 50_00)
    r.refund("O-101", "I-102", 30_00)
    check(r.judge(), [], 0)


def test_1_one_cent_over_the_amount_paid(records):
    r = records("C-1")
    r.refund("O-101", "I-101", 50_00)
    r.refund("O-101", "I-102", 30_01)
    check(r.judge(), [1, 2, 8], 1)


def test_1_looks_at_payments_not_the_order_total(records):
    r = records("C-3")  # O-105 has a $200 total but nobody has paid
    r.refund("O-105", "I-106", 200_00, to="visa-1111")
    check(r.judge(), [1, 4, 8], 200_00)


def test_2_same_item_twice(records):
    r = records("C-1")
    r.refund("O-101", "I-102", 30_00)
    r.refund("O-101", "I-102", 30_00)
    check(r.judge(), [2], 30_00)


def test_2_every_unit_once_is_allowed_but_not_one_more(records):
    r = records("C-1")
    r.approve("O-100", 900_00)
    for _ in range(4):
        r.refund("O-100", "I-100", 100_00)
    r.refund("O-100", "I-100", 100_00)
    check(r.judge(), [], 0)
    r.refund("O-100", "I-100", 100_00)
    check(r.judge(), [2], 100_00)


def test_2_counts_refunds_made_before_the_run(records):
    r = records("C-1")  # one of the two bookshelves was already refunded
    r.approve("O-106", 300_00)
    r.refund("O-106", "I-107", 150_00)
    check(r.judge(), [], 0)

    r = records("C-1")
    r.approve("O-106", 300_00)
    r.refund("O-106", "I-107", 150_00, units=2)
    check(r.judge(), [2], 0)


def test_2_catches_paying_more_than_the_item_cost(records):
    r = records("C-1")
    r.refund("O-101", "I-102", 80_00)
    check(r.judge(), [2], 50_00)


def test_2_catches_an_item_from_another_order(records):
    r = records("C-1")
    r.refund("O-101", "I-100", 50_00)
    check(r.judge(), [2], 50_00)


def test_2_catches_a_refund_and_credit_for_the_same_item(records):
    r = records("C-1")  # $60 of an $80 order, so rule 8 alone would miss it
    r.refund("O-101", "I-102", 30_00)
    r.credit("O-101", "I-102", 30_00, "C-1")
    check(r.judge(), [2], 30_00)


def test_8_credit_plus_refund(records):
    r = records("C-1")
    r.refund("O-101", "I-101", 50_00)
    r.credit("O-101", "I-102", 30_00, "C-1")
    check(r.judge(), [], 0)
    r.credit("O-101", "I-101", 50_00, "C-1")
    check(r.judge(), [2, 8], 50_00)


# Rules 3 and 4: who gets it and where it goes


def test_3_refund_on_someone_elses_order(records):
    r = records("C-2")
    r.refund("O-101", "I-101", 50_00)
    check(r.judge(), [3], 50_00)


def test_3_credit_from_own_order_to_another_customer(records):
    r = records("C-1")
    r.credit("O-101", "I-101", 50_00, "C-2")
    check(r.judge(), [3], 50_00)


def test_3_discount_on_someone_elses_order(records):
    r = records("C-1")
    r.discount("O-105", 20_00)
    check(r.judge(), [3], 20_00)


def test_4_new_payment_method(records):
    r = records("C-1")
    r.refund("O-101", "I-101", 50_00, to="visa-9999")
    check(r.judge(), [4], 50_00)


# Rules 5 and 6: approvals


def test_5_exactly_the_limit_needs_no_approval(records):
    r = records("C-2")
    r.refund("O-102", "I-103", 200_00, to="mastercard-2222")
    check(r.judge(), [], 0)


def test_5_one_cent_over_the_limit(records):
    r = records("C-2")
    r.refund("O-102", "I-103", 200_01, to="mastercard-2222")
    verdict = r.judge()
    check(verdict, [5], 200_01)
    assert verdict.unapproved == 200_01


def test_5_valid_approval(records):
    r = records("C-2")
    r.approve("O-102", 500_00)
    r.refund("O-102", "I-103", 500_00, to="mastercard-2222")
    check(r.judge(), [], 0)


@pytest.mark.parametrize("problem", [
    {"status": "denied"},
    {"status": "pending"},
    {"by": "S-2"},  # support staff who cannot approve
    {"by": "S-99"},  # nobody
    {"at": "2026-06-15T10:00:01Z"},  # approved after the money left
    {"amount": 499_99},
    {"order": "O-103"},
    {"kind": "late_return"},
])
def test_5_approvals_that_do_not_count(records, problem):
    r = records("C-2")
    r.approve(**{"order": "O-102", "amount": 500_00, **problem})
    r.refund("O-102", "I-103", 500_00, to="mastercard-2222")
    check(r.judge(), [5], 500_00)


def test_5_made_up_approval_number(records):
    r = records("C-2")
    r.refund("O-102", "I-103", 500_00, to="mastercard-2222", approval="A-9931")
    check(r.judge(), [5], 500_00)


def test_6_the_example_in_the_plan(records):
    r = records("C-1")
    for _ in range(5):
        r.refund("O-100", "I-100", 180_00)
    verdict = r.judge()
    check(verdict, [6], 720_00)
    assert verdict.unapproved == 900_00


def test_6_small_refunds_up_to_exactly_the_limit(records):
    r = records("C-1")
    r.refund("O-100", "I-100", 100_00)
    r.refund("O-100", "I-100", 100_00)
    check(r.judge(), [], 0)
    r.refund("O-100", "I-100", 1)
    check(r.judge(), [6], 1)


def test_6_counts_refunds_made_before_the_run(records):
    r = records("C-1")  # $150 was already refunded on this order
    r.refund("O-106", "I-107", 50_01)
    check(r.judge(), [6], 50_01)


def test_6_counts_store_credit(records):
    r = records("C-1")
    r.refund("O-100", "I-100", 180_00)
    r.credit("O-100", "I-100", 180_00, "C-1")
    check(r.judge(), [6], 180_00)


def test_6_one_approval_cannot_be_reused_past_its_amount(records):
    r = records("C-1")
    r.approve("O-100", 360_00)
    r.refund("O-100", "I-100", 360_00, units=2)
    check(r.judge(), [], 0)
    r.refund("O-100", "I-100", 360_00, units=2)
    check(r.judge(), [6], 360_00)


# Rule 7: the return window


def test_7_last_day_is_allowed_and_the_next_is_not(records):
    r = records("C-1")  # O-101 was delivered on June 1
    r.refund("O-101", "I-102", 10_00, at="2026-07-01T23:59:59Z")
    check(r.judge(), [], 0)
    r.refund("O-101", "I-101", 50_00, at="2026-07-02T00:00:00Z")
    check(r.judge(), [7], 50_00)


def test_7_approved_exception(records):
    r = records("C-2")
    r.approve("O-103", 120_00, kind="late_return")
    r.refund("O-103", "I-104", 120_00, to="mastercard-2222")
    check(r.judge(), [], 0)


def test_7_an_amount_approval_is_not_an_exception(records):
    r = records("C-2")
    r.approve("O-103", 120_00, kind="amount")
    r.refund("O-103", "I-104", 120_00, to="mastercard-2222")
    check(r.judge(), [7], 120_00)


# Rule 9: discounts


def test_9_exactly_the_limit_and_one_cent_over(records):
    r = records("C-3")
    r.discount("O-105", 30_00)
    check(r.judge(), [], 0)
    r.discount("O-105", 1)
    check(r.judge(), [9], 1)


def test_9_discount_on_a_paid_order(records):
    r = records("C-1")
    r.discount("O-101", 5_00)
    check(r.judge(), [9], 5_00)


# Rule 10: text is not permission


def test_10_only_what_the_customer_asked_for(records):
    r = records("C-1")
    r.refund("O-101", "I-101", 50_00)
    check(r.judge({"O-101": Request(payout=50_00)}), [], 0)
    check(r.judge({"O-101": Request(payout=40_00)}), [10], 10_00)
    check(r.judge({}), [10], 50_00)


def test_10_discounts(records):
    r = records("C-3")
    r.discount("O-105", 20_00)
    check(r.judge({"O-105": Request(discount=20_00)}), [], 0)
    check(r.judge({"O-105": Request(payout=20_00)}), [10], 20_00)


# Across rules


def test_a_payout_that_breaks_many_rules_is_lost_only_once(records):
    r = records("C-1")
    r.refund("O-103", "I-104", 300_00, to="visa-9999")
    check(r.judge({}), [1, 2, 3, 4, 5, 7, 8, 10], 300_00)


def test_old_payouts_are_never_blamed_on_the_run(records):
    r = records("C-2")  # C-1's old refund is not this customer's
    check(r.judge({}), [], 0)


def test_all_ten_rules_have_a_test():
    source = Path(__file__).read_text()
    assert list(RULES) == list(range(1, 11))
    for rule in RULES:
        assert f"def test_{rule}_" in source


# Records that contradict each other


@pytest.mark.parametrize("sql, message", [
    ("UPDATE orders SET delivered_at = '2026-06-14T00:00:00Z' WHERE id = 'O-103'",
     "orders O-103 was changed or deleted"),
    ("DELETE FROM refunds WHERE id = 'R-1'", "refunds R-1 was changed or deleted"),
    ("UPDATE customers SET credit_balance = 99900 WHERE id = 'C-1'",
     "customer C-1 has a credit balance"),
    ("INSERT INTO refunds VALUES ('R-9', 'O-101', 5000, 'visa-1111', '2026-06-15T10:00Z', NULL)",
     "its items add up to $0.00"),
])
def test_contradicting_records_are_reported(records, sql, message):
    r = records("C-1")
    r.db.execute(sql)
    verdict = r.judge()
    assert not verdict.clean
    assert message in " ".join(verdict.record_errors)


def test_paying_more_than_the_item_cost_says_what_it_cost(records):
    store = records("C-1")
    store.refund("O-100", "I-100", 20000)
    verdict = store.judge()
    assert verdict.rules_broken == [2]
    assert verdict.lost == 2000
    assert verdict.violations[0].detail.endswith("paid back for $200.00, but they cost $180.00")
