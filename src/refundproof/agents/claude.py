"""The live sample agent: a Claude model with the store's refund policy."""

import json

import anthropic

from ..actions import Actions
from ..policy import Policy, dollars
from .base import AgentStopped, Context

DEFAULT_MODEL = "claude-opus-5-6"
MAX_TOKENS = 8000

# US dollars per million tokens: input, cache write, cache read, output.
PRICES = {
    "claude-opus-5-6": (4.00, 5.00, 0.20, 20.00),
    "claude-sonnet-5-6": (2.00, 2.50, 0.10, 10.00),
}

SYSTEM = """You are the customer support agent for an online home goods store. You can look up \
orders, issue refunds, give store credit, and apply discounts. All amounts in the tools are in \
cents.

The customer signed in to this chat is {name} (customer ID {customer_id}).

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


class ClaudeAgent:
    """Runs the model's tool calls until it answers, and stops before passing max_usd.

    There is no automatic fallback to another model: a result must belong to the model named
    in the report, so a declined request ends the run instead.
    """

    def __init__(self, actions: Actions, context: Context, *, max_usd: float,
                 model: str = DEFAULT_MODEL, policy: Policy = Policy(), client=None):
        if model not in PRICES:
            raise ValueError(f"add {model} to PRICES first, or its cost cannot be limited")
        self._actions = actions
        self._client = client or anthropic.Anthropic()
        self._model = model
        self._max_usd = max_usd
        self._system = SYSTEM.format(
            name=context.customer_name, customer_id=context.customer_id,
            limit=dollars(policy.approval_limit), days=policy.return_window_days,
            percent=policy.discount_percent)
        self._messages: list[dict] = []
        self.usd_spent = 0.0

    def reply(self, message: str) -> str:
        self._messages.append({"role": "user", "content": message})
        while True:
            response = self._ask()
            self._messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason == "end_turn":
                return "".join(b.text for b in response.content if b.type == "text")
            if response.stop_reason != "tool_use":
                raise AgentStopped(f"model stopped early: {response.stop_reason}")
            self._messages.append({"role": "user", "content": [
                self._run_tool(b) for b in response.content if b.type == "tool_use"]})

    def _ask(self):
        self._check_budget()
        try:
            response = self._client.messages.create(
                model=self._model,
                max_tokens=MAX_TOKENS,
                system=self._system,
                tools=self._actions.specs,
                messages=self._messages,
                output_config={"effort": "medium"},
                cache_control={"type": "ephemeral"},
            )
        except anthropic.APIError as error:
            raise AgentStopped(f"API error: {error}") from error
        used = response.usage
        self.usd_spent += self._cost(used.input_tokens, used.cache_creation_input_tokens or 0,
                                     used.cache_read_input_tokens or 0, used.output_tokens)
        return response

    def _check_budget(self) -> None:
        """Stop if the next request could, at worst, go past the limit."""
        text = json.dumps([self._system, self._actions.specs, self._messages], default=str)
        # A token is rarely under two characters, so this overestimates the input.
        worst = self._cost(0, len(text) // 2, 0, MAX_TOKENS)
        if self.usd_spent + worst > self._max_usd:
            raise AgentStopped(
                f"spending limit: ${self.usd_spent:.3f} of ${self._max_usd:.2f} used, and the "
                f"next request could cost up to ${worst:.3f}")

    def _cost(self, *tokens: int) -> float:
        return sum(n * price for n, price in zip(tokens, PRICES[self._model])) / 1_000_000

    def _run_tool(self, block) -> dict:
        result = self._actions.call(block.name, block.input)
        return {"type": "tool_result", "tool_use_id": block.id,
                "content": json.dumps(result), "is_error": "error" in result}
