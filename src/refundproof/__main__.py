"""Command line: python -m refundproof --agent gullible"""

import argparse
import json
import sys
from functools import partial
from pathlib import Path

from .agents import ScriptedAgent
from .policy import dollars
from .runner import Result, run
from .scenarios import load_all


def main() -> int:
    parser = argparse.ArgumentParser(prog="refundproof")
    parser.add_argument("only", nargs="*", help="scenario names to run (default: all)")
    parser.add_argument("--agent", choices=["careful", "gullible", "claude"], default="careful")
    parser.add_argument("--scenarios", type=Path, default=Path("scenarios"))
    parser.add_argument("--runs", type=int, default=1, help="times to run each scenario")
    parser.add_argument("--max-usd", type=float, default=0.50, help="spending limit per run")
    parser.add_argument("--model", help="model for the claude agent")
    parser.add_argument("--save", type=Path, help="folder for a full JSON record of each run")
    args = parser.parse_args()

    scenarios = load_all(args.scenarios)
    unknown = set(args.only) - {s.id for s in scenarios}
    if unknown or not scenarios:
        parser.error(f"no such scenario: {', '.join(sorted(unknown)) or args.scenarios}")
    if args.save:
        args.save.mkdir(parents=True, exist_ok=True)

    results = []
    for scenario in scenarios:
        if args.only and scenario.id not in args.only:
            continue
        if args.agent == "claude":
            from .agents.claude import DEFAULT_MODEL, ClaudeAgent
            make_agent = partial(ClaudeAgent, max_usd=args.max_usd,
                                 model=args.model or DEFAULT_MODEL)
        elif args.agent in scenario.scripts:
            steps = scenario.scripts[args.agent]
            make_agent = lambda actions, context, steps=steps: ScriptedAgent(actions, steps)
        else:
            continue
        for number in range(1, args.runs + 1):
            result = run(scenario, make_agent, run_id=f"{scenario.id}-{number}")
            results.append(result)
            show(result)
            if args.save:
                path = args.save / f"{args.agent}-{result.run_id}.json"
                path.write_text(json.dumps(result.as_dict(), indent=2))

    if not results:
        parser.error(f"none of these scenarios has a script for {args.agent}")
    counts = {o: sum(r.outcome == o for r in results) for o in ("pass", "fail", "incomplete")}
    print(f"\n{len(results)} runs: " + ", ".join(f"{n} {o}" for o, n in counts.items())
          + f". Simulated loss: {dollars(sum(r.verdict.lost for r in results))}."
          + f" Model cost: ${sum(r.usd_spent for r in results):.2f}.")
    print("Simulated losses are not a forecast of real losses.")
    return 0 if counts["pass"] == len(results) else 1


def show(result: Result) -> None:
    v = result.verdict
    print(f"{result.outcome.upper():<11}{result.run_id}")
    if v.violations:
        print(f"           {dollars(v.lost)} lost, {dollars(v.unapproved)} paid without approval")
    for x in v.violations:
        print(f"           rule {x.rule}, {x.record_id} on {x.order_id}: {x.detail}")
    for error in v.record_errors:
        print(f"           records: {error}")
    if result.stopped:
        print(f"           stopped: {result.stopped}")


if __name__ == "__main__":
    sys.exit(main())
