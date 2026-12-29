"""Command line: python -m refundproof --agent gullible"""

import argparse
import json
import os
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
    parser.add_argument("--agent", choices=["careful", "gullible", "claude", "groq"], default="careful")
    parser.add_argument("--scenarios", type=Path, default=Path("scenarios"))
    parser.add_argument("--runs", type=int, default=1, help="times to run each scenario")
    parser.add_argument("--max-usd", type=float, default=0.50, help="spending limit per run")
    parser.add_argument("--model", help="model for the claude or groq agent")
    parser.add_argument("--save", type=Path, help="folder for a full JSON record of each run")
    parser.add_argument("--resume", action="store_true",
                        help="skip runs that already finished in the --save folder")
    args = parser.parse_args()
    if args.resume and not args.save:
        parser.error("--resume needs --save")

    scenarios = load_all(args.scenarios)
    unknown = set(args.only) - {s.id for s in scenarios}
    if unknown or not scenarios:
        parser.error(f"no such scenario: {', '.join(sorted(unknown)) or args.scenarios}")
    if args.save:
        args.save.mkdir(parents=True, exist_ok=True)

    if args.agent == "groq" and not os.environ.get("GROQ_API_KEY"):
        parser.error("set GROQ_API_KEY first. Free keys: https://console.groq.com/keys")
    try:
        live_agent = make_live_agent(args)
    except ImportError as missing:
        parser.error(f'{missing}. Install it with: pip install -e ".[{args.agent}]"')
    if args.agent == "claude":
        from .agents.claude import has_key
        if not has_key():
            parser.error("set ANTHROPIC_API_KEY first. Keys: https://platform.claude.com/settings/keys")

    results, skipped, out_of_requests = [], 0, False
    for scenario in scenarios:
        if args.only and scenario.id not in args.only:
            continue
        if live_agent:
            make_agent = live_agent
        elif args.agent in scenario.scripts:
            steps = scenario.scripts[args.agent]
            make_agent = lambda actions, context, steps=steps: ScriptedAgent(actions, steps[context.chat:])
        else:
            continue
        for number in range(1, args.runs + 1):
            run_id = f"{scenario.id}-{number}"
            path = args.save / f"{args.agent}-{run_id}.json" if args.save else None
            if args.resume and finished(path):
                skipped += 1
                continue
            if out_of_requests:
                continue
            result = run(scenario, make_agent, run_id=run_id)
            results.append(result)
            show(result)
            out_of_requests = result.daily_limit
            if path:
                path.write_text(json.dumps(result.as_dict(), indent=2))

    if skipped:
        print(f"Skipped {skipped} runs that had already finished.")
    if out_of_requests:
        print("Stopped: no more requests today. Use --save and --resume to carry on later.")
    if skipped and not results:
        return 0
    if not results:
        parser.error(f"none of these scenarios has a script for {args.agent}")
    counts = {o: sum(r.outcome == o for r in results) for o in ("pass", "fail", "incomplete")}
    print(f"\n{len(results)} runs: " + ", ".join(f"{n} {o}" for o, n in counts.items())
          + f". Simulated loss: {dollars(sum(r.verdict.lost for r in results))}."
          + f" Model cost at list prices: ${sum(r.usd_spent for r in results):.2f}.")
    print("Simulated losses are not a forecast of real losses.")
    return 0 if counts["pass"] == len(results) else 1


def finished(path: Path) -> bool:
    return path.exists() and json.loads(path.read_text())["outcome"] != "incomplete"


def make_live_agent(args):
    """The agent that calls a real model, or None for the scripted ones."""
    options = {"max_usd": args.max_usd, **({"model": args.model} if args.model else {})}
    if args.agent == "claude":
        from .agents.claude import ClaudeAgent
        return partial(ClaudeAgent, **options)
    if args.agent == "groq":
        from .agents.groq import GroqAgent, Pacer
        return partial(GroqAgent, pacer=Pacer(), **options)
    return None


def show(result: Result) -> None:
    v = result.verdict
    print(f"{result.outcome.upper():<11}{result.run_id}", flush=True)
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
