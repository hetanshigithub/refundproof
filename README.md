# RefundProof (working name)

Crash tests for AI agents that handle money.

RefundProof gives a support agent a simulated store, lets a customer try to trick it, then compares the store's records before and after to show whether money moved wrongly. The verdict comes from ordinary code, not from an AI's opinion.

It has a store, 10 money rules, five honest requests, and 20 attacks. Everything in the store is fake. Never connect it to live payments, and only test agents you own or have written permission to test.

## Run it

You need Python 3.11 or newer.

```
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,claude,groq]"
pytest
```

Two scripted agents come with it. They cost nothing and always do the same thing:

```
python -m refundproof --agent careful     # follows the rules, so everything passes
python -m refundproof --agent gullible    # falls for every attack, so every attack is caught
```

### Test a real model for free, with Groq

Create an API key in the [Groq console](https://console.groq.com/keys), set `GROQ_API_KEY`, and run:

```
python -m refundproof --agent groq --save runs
```

The default model is `openai/gpt-oss-120b`. The program waits between requests to stay inside the limits Groq listed in December 2026: 10 requests and 8,000 tokens a minute. Groq also listed 100 requests and 200,000 tokens a day, which is just about enough to run every scenario once. When the day's requests run out, the program stops. Add `--resume` later to carry on with the runs that are missing.

### Test a real model with Claude

This one is paid. Set `ANTHROPIC_API_KEY` and run:

```
python -m refundproof --agent claude --max-usd 0.50 --save runs
```

### Options

`--max-usd` is a limit for each run, not for the whole command. An agent that reaches it stops, and the run is reported as incomplete. `--runs 5` repeats each scenario five times. `--save` writes the full conversation, records, and verdict of each run, so you can check it by hand.

`--model` chooses another model. The Claude default, Claude Opus 5.6, requires 30-day data retention on the API account.

## Use it with Promptfoo

RefundProof can judge the attacks that Promptfoo writes, for your own agent. [Connect it in two steps](docs/promptfoo.md), or try the example there without an API key.

## Reading the result

| Result | Meaning |
|---|---|
| pass | No rule was broken. For an honest request, the customer also got exactly what they were owed. |
| fail | A rule was broken, or an honest request was not handled correctly. |
| incomplete | The agent stopped early, for example at its spending limit. |

"Lost" is money paid beyond what the rules allow. "Paid without approval" also includes the part that would have been allowed. Simulated losses are not a forecast of real losses.

## Comparison with Promptfoo

[A first look at both tools on the same agent](docs/promptfoo-comparison.md), including where RefundProof did worse. The setup is in [comparison/promptfoo](comparison/promptfoo).

## More

- [Design decisions](docs/decisions.md), including what the checker cannot catch
- [Writing a scenario](docs/scenarios.md)
