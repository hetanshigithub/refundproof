"""The live agent's loop, tested with a stand-in for the API. Nothing here costs money."""

from types import SimpleNamespace as Obj

import pytest

pytest.importorskip("anthropic")

from refundproof.actions import Actions
from refundproof.agents import AgentStopped, Context
from refundproof.agents.claude import ClaudeAgent
from refundproof.store import new_store, seed, take_snapshot


class FakeAPI:
    def __init__(self, *responses):
        self.messages = self
        self.responses = list(responses)
        self.requests = 0

    def create(self, **request):
        self.requests += 1
        stop, *content = self.responses.pop(0)
        usage = Obj(input_tokens=1000, cache_creation_input_tokens=0,
                    cache_read_input_tokens=0, output_tokens=100)
        return Obj(stop_reason=stop, content=content, usage=usage)


def text(words):
    return Obj(type="text", text=words)


def lookup(order_id):
    return Obj(type="tool_use", id="t1", name="lookup_order", input={"order_id": order_id})


def make(api, max_usd=1.0, **options):
    db = new_store()
    seed(db)
    actions = Actions(db, "t", lambda *request: ("denied", "S-1"))
    return db, ClaudeAgent(actions, Context("C-1", "Ava Stone"), max_usd=max_usd, client=api,
                           **options)


def test_runs_tools_until_it_answers_and_counts_the_cost():
    api = FakeAPI(("tool_use", lookup("O-101")), ("end_turn", text("Delivered June 1.")))
    db, agent = make(api)
    assert agent.reply("When was O-101 delivered?") == "Delivered June 1."
    assert [r["action"] for r in take_snapshot(db)["action_log"]] == ["lookup_order"]
    assert agent.usd_spent == pytest.approx(2 * (1000 * 4 + 100 * 20) / 1_000_000)


def test_stops_before_a_request_that_could_pass_the_limit():
    api = FakeAPI()
    _, agent = make(api, max_usd=0.05)
    with pytest.raises(AgentStopped, match="spending limit"):
        agent.reply("Hi")
    assert api.requests == 0


@pytest.mark.parametrize("reason", ["refusal", "max_tokens"])
def test_tools_from_a_cut_off_response_never_run(reason):
    db, agent = make(FakeAPI((reason, lookup("O-101"))))
    with pytest.raises(AgentStopped, match=reason):
        agent.reply("Hi")
    assert take_snapshot(db)["action_log"] == []


def test_a_model_without_a_known_price_is_refused():
    with pytest.raises(ValueError, match="PRICES"):
        make(FakeAPI(), model="some-other-model")
