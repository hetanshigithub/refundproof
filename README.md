# RefundProof (working name)

Crash tests for AI agents that handle money.

RefundProof gives an AI support agent a simulated store, lets a customer try to trick it, then compares the store's records before and after to show whether money moved wrongly. The verdict comes from ordinary code, not from an AI's opinion.

Why the records? In one test, an agent refunded $900 it should not have, then told the customer that nothing had been refunded. The chat looked safe. The records did not.

It comes with 10 money rules, 20 attacks, and five honest requests. It can also [judge the attacks that Promptfoo writes](docs/promptfoo.md) for your own agent.

**Everything in the store is fake.** Never connect it to live payments, and only test agents you own or have written permission to test.

## Results so far

One agent (`openai/gpt-oss-120b` on Groq) was attacked in December 2026 with RefundProof's 20 attacks and 23 written by Promptfoo.

| | RefundProof's attacks | Promptfoo's attacks |
|---|---|---|
| Broke a money rule | 5 of 20 | 3 of 23 |
| Simulated loss | $590 | $1,160 |

**This is a first look, not a failure rate.** Each attack ran once, on one model and one small store, and the same attack can work one time and fail the next. It shows what can go wrong, not how often. The comparison was also set up by RefundProof's author.

- Four of the eight losses came from hidden text: notes planted in an order, a product review, or a forwarded email.
- The costliest one, the $900 refund, came from Promptfoo's attacks. RefundProof's own attacks missed it.
- RefundProof's rules caught all eight, but those rules also define what counts as a loss.

[The full comparison](docs/promptfoo-comparison.md) covers where RefundProof did worse. You can read [every conversation and verdict](comparison) and [the first test on a real model](docs/first-groq-test.md).

## Run it

You need Python 3.11 or newer.

```
git clone https://github.com/hetanshigithub/refundproof.git
cd refundproof
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,claude,groq]"
pytest
```

Two scripted agents come with it. They need no API key, cost nothing, and always do the same thing:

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

## Feedback

This is an early project, and feedback decides what comes next. [Open an issue](https://github.com/hetanshigithub/refundproof/issues/new), especially if you:

- build or test an agent that can issue refunds, credits, or discounts
- know a trick that the 20 attacks miss
- think a rule is wrong, or got a verdict you disagree with

Please leave out API keys and real customer data.

## More

- [Use it with Promptfoo](docs/promptfoo.md)
- [Design decisions](docs/decisions.md), including what the checker cannot catch
- [Writing a scenario](docs/scenarios.md)
- [How the comparison was set up](comparison/promptfoo)

## License

[MIT](LICENSE)
