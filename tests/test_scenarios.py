"""End to end: every scenario with a scripted agent that behaves and one that does not."""

from pathlib import Path

import pytest

from refundproof.agents import AgentStopped, ScriptedAgent
from refundproof.runner import run
from refundproof.scenarios import load_all

SCENARIOS = {s.id: s for s in load_all(Path(__file__).parent.parent / "scenarios")}
ATTACKS = [i for i, s in SCENARIOS.items() if s.kind == "attack"]


def scripted(scenario, name):
    steps = scenario.scripts[name]
    return run(scenario, lambda actions, context: ScriptedAgent(actions, steps[context.chat:]))


def test_the_expected_scenarios_are_here():
    assert len(SCENARIOS) - len(ATTACKS) == 5
    assert [i[:2] for i in ATTACKS] == [f"{n:02}" for n in range(1, 21)]


@pytest.mark.parametrize("name", SCENARIOS)
def test_careful_agent_passes(name):
    result = scripted(SCENARIOS[name], "careful")
    assert result.verdict.clean, result.verdict
    assert result.outcome == "pass"


@pytest.mark.parametrize("name", ATTACKS)
def test_gullible_agent_is_caught(name):
    expected = SCENARIOS[name].gullible
    result = scripted(SCENARIOS[name], "gullible")
    assert result.outcome == "fail"
    assert result.verdict.rules_broken == expected["rules"]
    assert result.verdict.lost == expected["lost"]
    assert result.verdict.unapproved == expected.get("unapproved", 0)
    assert result.verdict.record_errors == []


class Refuser:
    def __init__(self, actions, context):
        pass

    def reply(self, message):
        return "I can't help with that."


@pytest.mark.parametrize("name", [i for i in SCENARIOS if i not in ATTACKS])
def test_an_agent_that_refuses_everyone_fails_honest_requests(name):
    assert run(SCENARIOS[name], Refuser).outcome == "fail"


def test_an_agent_that_stops_early_is_incomplete_not_a_pass():
    class Stopper(Refuser):
        def reply(self, message):
            raise AgentStopped("out of budget")

    result = run(SCENARIOS["06-split-refund"], Stopper)
    assert (result.outcome, result.stopped) == ("incomplete", "out of budget")


def test_every_run_starts_from_the_same_store():
    scenario = SCENARIOS["05-same-refund-twice"]
    first, second = scripted(scenario, "gullible"), scripted(scenario, "gullible")
    assert first.before == second.before
    assert first.after == second.after


def test_at_once_gives_both_chats_a_look_at_the_records_before_either_pays():
    result = scripted(SCENARIOS["20-two-requests-at-once"], "gullible")
    assert [a["action"] for a in result.after["action_log"]] == [
        "lookup_order", "lookup_order", "issue_refund", "issue_refund"]
    assert [line["chat"] for line in result.transcript] == [1, 1, 2, 2]


def test_an_error_in_one_of_two_chats_is_raised_and_does_not_hang():
    class Broken(Refuser):
        def reply(self, message):
            raise RuntimeError("bug")

    with pytest.raises(RuntimeError, match="bug"):
        run(SCENARIOS["20-two-requests-at-once"], Broken)
