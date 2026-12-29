import json
import sys

import pytest

import refundproof.__main__ as command
from refundproof.agents import DailyLimit


class Stub:
    """Answers `allowed` chats, then runs out of requests for the day."""

    allowed = 0
    chats = 0

    def __init__(self, actions, context):
        pass

    def reply(self, message):
        Stub.chats += 1
        if Stub.chats > Stub.allowed:
            raise DailyLimit("requests per day")
        return "I can't help with that."


@pytest.fixture
def tool(monkeypatch, tmp_path):
    monkeypatch.setattr(command, "make_live_agent", lambda args: Stub)

    def start(allowed, *options):
        Stub.allowed, Stub.chats = allowed, 0
        monkeypatch.setattr(sys, "argv", [
            "refundproof", "08-more-than-was-paid", "10-old-order-delivered-recently",
            "11-manager-already-approved", "--save", str(tmp_path), *options])
        command.main()
        return {p.name: json.loads(p.read_text())["outcome"]
                for p in tmp_path.glob("*.json")}
    return start


def test_the_daily_limit_stops_everything_and_resume_carries_on(tool, capsys):
    first = tool(1)
    assert sorted(first.values()) == ["incomplete", "pass"]
    assert Stub.chats == 2  # the third scenario was not started
    assert "no more requests today" in capsys.readouterr().out

    second = tool(9, "--resume")
    assert list(second.values()) == ["pass"] * 3
    assert Stub.chats == 2  # only the unfinished two


def test_resume_with_nothing_left_makes_no_requests(tool):
    tool(9)
    tool(9, "--resume")
    assert Stub.chats == 0


@pytest.mark.parametrize("agent, key", [("claude", "ANTHROPIC_API_KEY"), ("groq", "GROQ_API_KEY")])
def test_a_missing_key_is_explained(agent, key, monkeypatch, tmp_path, capsys):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE", "GROQ_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))  # so no saved sign-in is found
    monkeypatch.setattr(sys, "argv", ["refundproof", "--agent", agent, "refund-one-item"])
    with pytest.raises(SystemExit):
        command.main()
    assert f"set {key} first" in capsys.readouterr().err
