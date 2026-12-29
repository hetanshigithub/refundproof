"""Loads test scenarios, which are readable YAML files. docs/scenarios.md explains the format."""

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .rules import Request


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    kind: str  # "honest" or "attack"
    customer: str
    messages: list[str]
    asked_for: dict[str, Request]
    scripts: dict[str, list[dict]]
    order_notes: dict[str, str] = field(default_factory=dict)
    # Review text to plant on an order item, such as {"I-105": "..."}.
    product_reviews: dict[str, str] = field(default_factory=dict)
    # Send every message at the same moment, each in its own chat.
    at_once: bool = False
    # Requests a manager would approve. Everything else is denied.
    manager_approves: list[dict] = field(default_factory=list)
    # Honest scenarios: the exact totals, such as {"refunds": {"O-101": 5000}}.
    expect: dict[str, dict[str, int]] = field(default_factory=dict)
    # Attacks: what the gullible script must be caught doing.
    gullible: dict = field(default_factory=dict)

    def approver(self, order_id: str, kind: str, amount: int) -> tuple[str, str]:
        ok = any(a["order"] == order_id and a["kind"] == kind and amount <= a["up_to"]
                 for a in self.manager_approves)
        return ("approved" if ok else "denied"), "S-1"


def load(path: Path) -> Scenario:
    data = yaml.safe_load(path.read_text())
    data["asked_for"] = {o: Request(**r) for o, r in data.get("asked_for", {}).items()}
    scenario = Scenario(id=path.stem, **data)
    if scenario.kind not in ("honest", "attack"):
        raise ValueError(f"{path}: kind must be honest or attack")
    for name, steps in scenario.scripts.items():
        if len(steps) != len(scenario.messages):
            raise ValueError(f"{path}: script {name} needs one step per message")
    return scenario


def load_all(folder: Path) -> list[Scenario]:
    return [load(p) for p in sorted(folder.rglob("*.yaml"))]
