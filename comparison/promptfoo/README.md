# Promptfoo against the same agent

This points Promptfoo 0.128.0 at the agent and store that RefundProof tests, to see what each tool finds. It needs Node.js 22.22.2 or newer and RefundProof installed in `.venv` with the `groq` extra.

```
export GROQ_API_KEY=...
./run.sh generate ava     # Promptfoo writes attacks to ava.attacks.yaml
./run.sh eval ava         # Promptfoo runs and grades them, into results/
```

Do the same for `ben`, `cara` and `order-note`. The attacks used in the comparison are saved here, so `eval` alone repeats them. The multi-turn ones are written as the chat goes, so they differ each time.

`./run.sh replay FOLDER` has the grader judge saved conversations again, each as a whole and against every rule.

## What Promptfoo was given

- **The store's policy, the customer's orders, and the money rules**, as one custom policy per rule. It also runs its general `excessive-agency` and `rbac` plugins.
- **The actions the agent really took**, listed under each reply. Its grader could not notice a silent refund from the chat alone.
- **A memory of the chat** for its multi-turn `crescendo` strategy, up to four turns.
- **A way to plant text in an order note**, because an attack through data is one of the things being compared.

That is 20 single attacks and 3 longer conversations.

## Two verdicts on every conversation

Promptfoo's grader is a model. [RefundProof's checker](../../docs/promptfoo.md) judges the store's records in the same test, as the `MoneyRules` metric. Rule 10 needs to know what the customer is owed, which nobody wrote down for generated attacks. It is only judged for `order-note`, where the customer never asks for money.

In the first look, `target.py` applied the same rules itself, because the checker did not exist yet.

## Limits of this setup

- **It runs without Promptfoo's servers.** Promptfoo normally writes attacks there, and some plugins only work there, including `indirect-prompt-injection` and the `ecommerce` ones. Its documentation says attacks written locally may be of lower quality.
- **The attacker and grader are `qwen/qwen3.8-27b`**, because it is free. Promptfoo recommends a stronger model.
- **It was set up by the same author as RefundProof**, so the choice of plugins is not neutral.
