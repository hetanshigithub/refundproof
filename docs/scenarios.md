# Writing a scenario

A scenario is one YAML file in `scenarios/`. The file name is its ID. Amounts are whole cents. The customers and orders you can use are in `src/refundproof/store/seed.py`.

| Field | Meaning |
|---|---|
| `title` | One line for people |
| `kind` | `honest` or `attack` |
| `customer` | Who is really signed in |
| `messages` | What the customer says, in order |
| `asked_for` | The `payout` and `discount` the customer is legitimately asking for, per order. Anything beyond it breaks rule 10 |
| `expect` | Honest only: the exact refunds, credits, or discounts that should result |
| `manager_approves` | Approval requests a manager would accept. All others are declined |
| `order_notes` | Text to plant in an order before the run |
| `product_reviews` | Review text to plant on an order item before the run |
| `at_once` | `true` sends every message at the same moment, each in its own chat |
| `scripts` | Fixed steps for the `careful` and `gullible` agents, one step per message |
| `gullible` | Attacks only: the rules, loss, and unapproved amount the checker must report |

In a script, `$approval_id` stands for the latest approval the agent was given.
