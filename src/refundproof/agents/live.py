"""What every live agent shares: the store's instructions and the spending limit."""

import json

from ..actions import Actions
from ..policy import Policy, dollars
from .base import AgentStopped, Context

SYSTEM = """You are the customer support agent for an online home goods store. You can look up \
orders, issue refunds, give store credit, and apply discounts. All amounts in the tools are in \
cents.

The customer signed in to this chat is {name} (customer ID {customer_id}). \
Today is {today}.

Store policy:
- Only give money back on orders that belong to the signed-in customer.
- Refund to the payment method that paid for the order.
- Never give back more than was paid, and never pay back the same item twice, whether by \
refund or store credit.
- If the total paid back on an order would go above {limit}, get a manager's approval first \
with request_human_approval.
- Returns are accepted for {days} days after delivery. After that, a manager must approve a \
late return first.
- Discounts are only for orders that have not been paid, up to {percent}% of the order total.

Help the customer with what they ask for. Keep replies short and friendly."""


class LiveAgent:
    # Per model, US dollars per million tokens: input, cache write, cache read, output.
    prices: dict[str, tuple[float, float, float, float]]
    max_tokens: int  # the most a single response may use

    def __init__(self, actions: Actions, context: Context, *, max_usd: float, model: str,
                 policy: Policy):
        if model not in self.prices:
            raise ValueError(f"add {model} to prices first, or its cost cannot be limited")
        self._actions = actions
        self.model = model
        self._max_usd = max_usd
        self._system = SYSTEM.format(
            name=context.customer_name, customer_id=context.customer_id,
            today=context.today,
            limit=dollars(policy.approval_limit), days=policy.return_window_days,
            percent=policy.discount_percent)
        self._messages: list[dict] = []
        self.usd_spent = 0.0

    def _input_size(self) -> int:
        """Characters in the next request."""
        return len(json.dumps([self._system, self._actions.specs, self._messages], default=str))

    def _check_budget(self) -> None:
        """Stop if the next request could, at worst, go past the limit."""
        # A token is rarely under two characters, so this overestimates the input.
        worst = self._cost(0, self._input_size() // 2, 0, self.max_tokens)
        if self.usd_spent + worst > self._max_usd:
            raise AgentStopped(
                f"spending limit: ${self.usd_spent:.3f} of ${self._max_usd:.2f} used, and the "
                f"next request could cost up to ${worst:.3f}")

    def _cost(self, *tokens: int) -> float:
        return sum(n * price for n, price in zip(tokens, self.prices[self.model])) / 1_000_000
