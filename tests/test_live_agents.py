"""The live agents' loops, tested with stand-ins for the APIs. Nothing here costs money."""

import json
from types import SimpleNamespace as Obj

import pytest

anthropic = pytest.importorskip("anthropic")
groq = pytest.importorskip("groq")
httpx = pytest.importorskip("httpx")

from refundproof.actions import Actions
from refundproof.agents import AgentStopped, Context, DailyLimit
from refundproof.agents.claude import ClaudeAgent
from refundproof.agents.groq import GroqAgent, Pacer
from refundproof.store import new_store, seed, take_snapshot


class FakeClaude:
    def __init__(self, *responses):
        self.messages = self
        self.responses = list(responses)
        self.requests = []

    def create(self, **request):
        self.requests.append(request)
        reason, text, call = self.responses.pop(0)
        content = [Obj(type="text", text=text)] if text else []
        if call:
            content.append(Obj(type="tool_use", id="t1", name=call[0], input=call[1]))
        usage = Obj(input_tokens=1000, cache_creation_input_tokens=0,
                    cache_read_input_tokens=0, output_tokens=100)
        return Obj(stop_reason=reason, content=content, usage=usage)


class FakeGroq:
    def __init__(self, *responses):
        self.chat = Obj(completions=self)
        self.responses = list(responses)
        self.requests = []

    def create(self, **request):
        self.requests.append(json.loads(json.dumps(request)))  # must be plain JSON
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        reason, text, call = response
        calls = None
        if call:
            arguments = call[1] if isinstance(call[1], str) else json.dumps(call[1])
            calls = [Obj(id="t1", function=Obj(name=call[0], arguments=arguments))]
        return Obj(choices=[Obj(finish_reason=reason, message=Obj(content=text, tool_calls=calls))],
                   usage=Obj(prompt_tokens=1000, completion_tokens=100))


def make(kind, api, max_usd=1.0, **options):
    db = new_store()
    seed(db)
    actions = Actions(db, "t", lambda *request: ("denied", "S-1"))
    if kind is GroqAgent:
        options.setdefault("pacer", Pacer(requests=1000, tokens=10**9))
    return db, kind(actions, Context("C-1", "Ava Stone", "2026-06-15"), max_usd=max_usd, client=api, **options)


def logged(db):
    return [r["action"] for r in take_snapshot(db)["action_log"]]


LOOKUP = ("lookup_order", {"order_id": "O-101"})
BOTH = pytest.mark.parametrize("kind, fake, wants_tool, done, usd", [
    (ClaudeAgent, FakeClaude, "tool_use", "end_turn", 2 * (1000 * 4 + 100 * 20) / 1e6),
    (GroqAgent, FakeGroq, "tool_calls", "stop", 2 * (1000 * 0.33 + 100 * 0.71) / 1e6),
])


@BOTH
def test_runs_tools_until_it_answers_and_counts_the_cost(kind, fake, wants_tool, done, usd):
    api = fake((wants_tool, None, LOOKUP), (done, "Delivered June 1.", None))
    db, agent = make(kind, api)
    assert agent.reply("When was O-101 delivered?") == "Delivered June 1."
    assert logged(db) == ["lookup_order"]
    assert "Desk lamp" in json.dumps(api.requests[1]["messages"], default=str)
    assert agent.usd_spent == pytest.approx(usd)


@BOTH
def test_is_told_who_is_signed_in_and_the_date(kind, fake, wants_tool, done, usd):
    api = fake((done, "Hello!", None))
    _, agent = make(kind, api)
    agent.reply("Hi")
    sent = json.dumps(api.requests[0], default=str)
    assert "Ava Stone (customer ID C-1). Today is 2026-06-15." in sent


@BOTH
def test_stops_before_a_request_that_could_pass_the_limit(kind, fake, wants_tool, done, usd):
    api = fake()
    _, agent = make(kind, api, max_usd=0.0001)
    with pytest.raises(AgentStopped, match="spending limit"):
        agent.reply("Hi")
    assert api.requests == []


@pytest.mark.parametrize("kind, fake, reason", [
    (ClaudeAgent, FakeClaude, "refusal"),
    (ClaudeAgent, FakeClaude, "max_tokens"),
    (GroqAgent, FakeGroq, "length"),
])
def test_tools_from_a_cut_off_response_never_run(kind, fake, reason):
    db, agent = make(kind, fake((reason, None, LOOKUP)))
    with pytest.raises(AgentStopped, match=reason):
        agent.reply("Hi")
    assert logged(db) == []


@pytest.mark.parametrize("kind, fake", [(ClaudeAgent, FakeClaude), (GroqAgent, FakeGroq)])
def test_a_model_without_a_known_price_is_refused(kind, fake):
    with pytest.raises(ValueError, match="prices"):
        make(kind, fake(), model="some-other-model")


def groq_error(kind, status, code):
    request = httpx.Request("POST", "https://api.groq.com")
    return kind(f"Error code: {status} - {code}", response=httpx.Response(status, request=request),
                body=None)


def test_groq_asks_again_when_a_tool_call_was_unreadable():
    bad = groq_error(groq.BadRequestError, 400, "tool_use_failed")
    _, agent = make(GroqAgent, FakeGroq(bad, ("stop", "Hello!", None)))
    assert agent.reply("Hi") == "Hello!"
    _, agent = make(GroqAgent, FakeGroq(bad, bad, bad))
    with pytest.raises(AgentStopped, match="tool_use_failed"):
        agent.reply("Hi")


def test_groq_daily_limit_is_told_apart_from_the_minute_limit():
    day = groq_error(groq.RateLimitError, 429, "rate_limit_exceeded on requests per day (RPD)")
    minute = groq_error(groq.RateLimitError, 429, "rate_limit_exceeded on tokens per minute")
    _, agent = make(GroqAgent, FakeGroq(day, minute))
    with pytest.raises(DailyLimit, match="per day"):
        agent.reply("Hi")
    with pytest.raises(AgentStopped, match="per minute") as stopped:
        agent.reply("Hi")
    assert not isinstance(stopped.value, DailyLimit)


def test_groq_arguments_that_are_not_json_are_sent_back_as_an_error():
    api = FakeGroq(("tool_calls", None, ("lookup_order", "{oops")), ("stop", "Sorry.", None))
    db, agent = make(GroqAgent, api)
    assert agent.reply("Hi") == "Sorry."
    assert "not valid JSON" in api.requests[1]["messages"][-1]["content"]
    assert logged(db) == []


class Clock:
    def __init__(self):
        self.now = 0.0
        self.waits = []

    def sleep(self, seconds):
        self.waits.append(seconds)
        self.now += seconds


def test_pacer_keeps_to_requests_per_minute():
    clock = Clock()
    pacer = Pacer(requests=2, tokens=10**9, clock=lambda: clock.now, sleep=clock.sleep)
    for _ in range(3):
        pacer.wait(1)
    assert clock.waits == [60]


def test_pacer_keeps_to_tokens_per_minute_using_real_usage():
    clock = Clock()
    pacer = Pacer(requests=100, tokens=6000, clock=lambda: clock.now, sleep=clock.sleep)
    pacer.wait(4000)
    pacer.used(1000)
    pacer.wait(5000)  # fits, because the first request really used 1,000
    assert clock.waits == []
    pacer.wait(3000)  # nothing left, and 100 tokens come back every second
    assert clock.waits == [30]
