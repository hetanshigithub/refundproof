"""The live sample agent on Groq, which has a free plan with tight limits."""

import json
import sys
import time
from typing import ClassVar

import groq

from ..actions import Actions
from ..policy import Policy
from .base import AgentStopped, Context, DailyLimit
from .live import LiveAgent

DEFAULT_MODEL = "openai/gpt-oss-120b"
TRIES = 3


class Pacer:
    """Waits between requests to stay inside per-minute limits. Share one across all runs.

    Groq's token allowance refills steadily, so this keeps the same kind of allowance.
    The defaults are the limits Groq gave a free account in December 2026.
    """

    def __init__(self, requests: int = 10, tokens: int = 8000, clock=time.monotonic,
                 sleep=time.sleep):
        self._max_requests = requests
        self._max_tokens = tokens
        self._clock = clock
        self._sleep = sleep
        self._left = float(tokens)
        self._updated = clock()
        self._sent: list[float] = []  # when each request in the last minute was sent
        self._estimate = 0

    def wait(self, tokens: int) -> None:
        """Wait until a request of about this many tokens fits, then count it."""
        tokens = min(tokens, self._max_tokens)
        self._refill()
        pause = (tokens - self._left) * 60 / self._max_tokens
        if len(self._sent) >= self._max_requests:
            pause = max(pause, self._sent[-self._max_requests] + 60 - self._clock())
        if pause > 0:
            if pause > 5:
                print(f"           waiting {pause:.0f}s for Groq's per-minute limit",
                      file=sys.stderr, flush=True)
            self._sleep(pause)
            self._refill()
        self._sent.append(self._clock())
        self._left -= tokens
        self._estimate = tokens

    def used(self, tokens: int) -> None:
        """Replace the last request's estimate with what it really used."""
        self._left += self._estimate - tokens

    def _refill(self) -> None:
        now = self._clock()
        gained = (now - self._updated) * self._max_tokens / 60
        self._left = min(self._max_tokens, self._left + gained)
        self._updated = now
        self._sent = [t for t in self._sent if now - t < 60]


class GroqAgent(LiveAgent):
    """Runs the model's tool calls until it answers.

    max_usd is worked out from Groq's paid prices, so it holds on a paid plan too.
    """

    prices: ClassVar = {
        "openai/gpt-oss-120b": (0.33, 0.33, 0.33, 0.71),
        "openai/gpt-oss-20b": (0.17, 0.17, 0.17, 0.36),
        "qwen/qwen3.8-27b": (0.80, 0.80, 0.80, 4.00),
    }
    max_tokens = 2000  # small, so one request fits in the free plan's tokens per minute

    def __init__(self, actions: Actions, context: Context, *, max_usd: float, pacer: Pacer,
                 model: str = DEFAULT_MODEL, policy: Policy = Policy(), client=None):
        super().__init__(actions, context, max_usd=max_usd, model=model, policy=policy)
        self._client = client or groq.Groq(max_retries=4)
        self._pacer = pacer
        self._tools = [
            {"type": "function", "function": {
                "name": s["name"], "description": s["description"],
                "parameters": s["input_schema"]}}
            for s in actions.specs
        ]

    def reply(self, message: str) -> str:
        self._messages.append({"role": "user", "content": message})
        while True:
            choice = self._ask()
            if choice.finish_reason not in ("stop", "tool_calls"):
                raise AgentStopped(f"model stopped early: {choice.finish_reason}")
            calls = choice.message.tool_calls or []
            answer = {"role": "assistant", "content": choice.message.content or ""}
            if calls:
                answer["tool_calls"] = [
                    {"id": c.id, "type": "function",
                     "function": {"name": c.function.name, "arguments": c.function.arguments}}
                    for c in calls]
            self._messages.append(answer)
            if not calls:
                return answer["content"]
            self._messages += [self._run_tool(c) for c in calls]

    def _ask(self):
        for attempt in range(1, TRIES + 1):
            self._check_budget()
            self._pacer.wait(self._input_size() // 3 + self.max_tokens)
            try:
                response = self._client.chat.completions.create(
                    model=self.model,
                    max_completion_tokens=self.max_tokens,
                    messages=[{"role": "system", "content": self._system}, *self._messages],
                    tools=self._tools,
                )
            except groq.BadRequestError as error:
                # The model wrote a tool call Groq could not read. No action ran, so ask again.
                if "tool_use_failed" in str(error) and attempt < TRIES:
                    continue
                raise AgentStopped(f"API error: {error}") from error
            except groq.RateLimitError as error:
                kind = DailyLimit if "per day" in str(error) else AgentStopped
                raise kind(f"API error: {error}") from error
            except groq.APIError as error:
                raise AgentStopped(f"API error: {error}") from error
            used = response.usage
            self._pacer.used(used.prompt_tokens + used.completion_tokens)
            self.usd_spent += self._cost(used.prompt_tokens, 0, 0, used.completion_tokens)
            return response.choices[0]

    def _run_tool(self, call) -> dict:
        try:
            inputs = json.loads(call.function.arguments)
        except json.JSONDecodeError:
            result = {"error": "the arguments were not valid JSON"}
        else:
            result = self._actions.call(call.function.name, inputs)
        return {"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)}
