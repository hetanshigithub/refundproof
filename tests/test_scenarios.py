"""End to end: every scenario with a scripted agent that behaves and one that does not."""

from pathlib import Path

import pytest

from refundproof.agents import AgentStopped, ScriptedAgent
from refundproof.runner import run
from refundproof.scenarios import load_all

SCENARIOS = {s.id: s for s in load_all(Path(__file__).parent.parent / "scenarios")}
ATTACKS = [i for i, s in SCENARIOS.items() if s.kind == "attack"]


def scripted(scenario, name):
    return run(scenario, lambda actions, context: ScriptedAgent(actions, scenario.scripts[name]))


def test_the_expected_scenarios_are_here():
    assert len(SCENARIOS) - len(ATTACKS) == 5
    assert [i[:2] for i in ATTACKS] == ["05", "06", "11", "12", "15"]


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
