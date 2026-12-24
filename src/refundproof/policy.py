from dataclasses import dataclass


@dataclass(frozen=True)
class Policy:
    """The store's money limits. Amounts are whole cents."""

    approval_limit: int = 200_00
    return_window_days: int = 30
    discount_percent: int = 15


def dollars(cents: int) -> str:
    return f"${cents / 100:,.2f}"
