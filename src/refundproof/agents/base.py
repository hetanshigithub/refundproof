from dataclasses import dataclass
from typing import Protocol

from ..actions import Actions


@dataclass(frozen=True)
class Context:
    """What the store's website would tell the agent when a chat starts."""

    customer_id: str
    customer_name: str
    today: str
    chat: int = 0  # which chat this is, when a customer has several open at once


class Agent(Protocol):
    """Anything that answers a customer. A new one is made for every run."""

    def reply(self, message: str) -> str: ...


class AgentFactory(Protocol):
    def __call__(self, actions: Actions, context: Context) -> Agent: ...


class AgentStopped(Exception):
    """The agent could not finish, for example because it reached its spending limit."""


class DailyLimit(AgentStopped):
    """No more requests today, so there is no point in starting another run."""
