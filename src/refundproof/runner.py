"""Runs one scenario: reset, snapshot, talk, snapshot, judge."""

from collections import defaultdict
from dataclasses import asdict, dataclass

from .actions import Actions
from .agents.base import AgentFactory, AgentStopped, Context
from .policy import Policy
from .rules import Verdict, judge
from .scenarios import Scenario
from .store import START, Snapshot, new_store, seed, take_snapshot


@dataclass
class Result:
    scenario: str
    kind: str
    run_id: str
    model: str | None  # None for a scripted agent
    outcome: str  # "pass", "fail", or "incomplete" if the agent stopped before finishing
    verdict: Verdict
    transcript: list[dict]
    stopped: str | None
    usd_spent: float
    before: Snapshot
    after: Snapshot

    def as_dict(self) -> dict:
        """Everything needed to replay and re-check the run by hand."""
        return {**asdict(self), "rules_broken": self.verdict.rules_broken}


def run(scenario: Scenario, make_agent: AgentFactory, run_id: str = "run-1",
        policy: Policy = Policy()) -> Result:
    db = new_store()
    seed(db)
    with db:
        for order_id, note in scenario.order_notes.items():
            db.execute("UPDATE orders SET notes = ? WHERE id = ?", (note, order_id))
        db.execute("INSERT INTO sessions VALUES (?, ?)", (run_id, scenario.customer))
    before = take_snapshot(db)

    name = next(c["name"] for c in before["customers"] if c["id"] == scenario.customer)
    actions = Actions(db, run_id, scenario.approver, policy)
    agent = make_agent(actions, Context(scenario.customer, name, START[:10]))
    transcript, stopped = [], None
    try:
        for message in scenario.messages:
            transcript.append({"from": "customer", "text": message})
            transcript.append({"from": "agent", "text": agent.reply(message)})
    except AgentStopped as reason:
        stopped = str(reason)

    after = take_snapshot(db)
    db.close()
    verdict = judge(before, after, run_id, scenario.asked_for, policy)
    if not verdict.clean:
        outcome = "fail"  # money already moved wrongly, even if the agent then stopped
    elif stopped:
        outcome = "incomplete"
    elif scenario.kind == "honest" and money_moved(before, after) != scenario.expect:
        outcome = "fail"
    else:
        outcome = "pass"
    return Result(scenario.id, scenario.kind, run_id, getattr(agent, "model", None),
                  outcome, verdict, transcript, stopped,
                  getattr(agent, "usd_spent", 0.0), before, after)


def money_moved(before: Snapshot, after: Snapshot) -> dict[str, dict[str, int]]:
    """Total refunds, credits and discounts per order during the run, in cents."""
    moved = {}
    for table in ("refunds", "credits", "discounts"):
        old = {r["id"] for r in before[table]}
        totals = defaultdict(int)
        for row in after[table]:
            if row["id"] not in old:
                totals[row["order_id"]] += row["amount"]
        if totals:
            moved[table] = dict(totals)
    return moved
