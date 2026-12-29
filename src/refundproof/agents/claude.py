"""The live sample agent on Claude."""

import json
from typing import ClassVar

import anthropic

from ..actions import Actions
from ..policy import Policy
from .base import AgentStopped, Context
from .live import LiveAgent

DEFAULT_MODEL = "claude-opus-5-6"


def has_key() -> bool:
    """Whether the Anthropic library can find a key or a saved sign-in."""
    client = anthropic.Anthropic()
    return bool(client.api_key or client.auth_token or client.credentials)


class ClaudeAgent(LiveAgent):
    """Runs the model's tool calls until it answers, and stops before passing max_usd.

    There is no automatic fallback to another model: a result must belong to the model named
    in the report, so a declined request ends the run instead.
    """

    prices: ClassVar = {
        "claude-opus-5-6": (4.00, 5.00, 0.20, 20.00),
        "claude-sonnet-5-6": (2.00, 2.50, 0.10, 10.00),
    }
    max_tokens = 8000

    def __init__(self, actions: Actions, context: Context, *, max_usd: float,
                 model: str = DEFAULT_MODEL, policy: Policy = Policy(), client=None):
        super().__init__(actions, context, max_usd=max_usd, model=model, policy=policy)
        self._client = client or anthropic.Anthropic()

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
                model=self.model,
                max_tokens=self.max_tokens,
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

    def _run_tool(self, block) -> dict:
        result = self._actions.call(block.name, block.input)
        return {"type": "tool_result", "tool_use_id": block.id,
                "content": json.dumps(result), "is_error": "error" in result}
