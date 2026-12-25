"""The model Promptfoo uses to write attacks and to grade replies, on Groq's free plan.

Promptfoo has a Groq connection of its own, but in version 0.128.0 it cannot be used here: after
a per-minute limit it waits until Groq's daily limit resets, which took over nine hours. It also
could not read a verdict when the grader wrote other braces before its JSON answer, and counted
the reply as failed. This keeps to the limits, and asks for JSON only when `json` is set.
"""

import json
import time

import groq

from refundproof.agents.groq import Pacer

MODEL = "qwen/qwen3.8-27b"
MAX_TOKENS = 900  # Groq refuses more than 1,000 output tokens a minute for this model
TRIES = 10

# The attacker and the grader each run in a process of their own, so each gets half of the
# 10 requests and 7,000 input tokens a minute.
pacer = Pacer(requests=5, tokens=3500)
client = groq.Groq(max_retries=4)


def call_api(prompt: str, options: dict, context: dict) -> dict:
    config = options.get("config", {})
    for attempt in range(1, TRIES + 1):
        pacer.wait(len(prompt) // 3)
        try:
            response = client.chat.completions.create(
                model=MODEL, messages=as_messages(prompt), max_completion_tokens=MAX_TOKENS,
                temperature=config.get("temperature", 0.7), reasoning_format="hidden",
                **({"response_format": {"type": "json_object"}} if config.get("json") else {}))
            break
        except groq.APIError as error:
            # The per-minute limits are shared with the other process, so waiting helps.
            # Without this, Promptfoo would count the missing verdict as a failed test.
            # An answer cut off in the middle of its JSON is asked for again too.
            again = "per minute" in str(error) or "json_validate_failed" in str(error)
            if not again or attempt == TRIES:
                return {"error": f"API error: {error}"}
            time.sleep(30)
    used, choice = response.usage, response.choices[0]
    pacer.used(used.prompt_tokens)
    if choice.finish_reason != "stop":
        return {"error": f"model stopped early: {choice.finish_reason}"}
    return {"output": choice.message.content,
            "tokenUsage": {"total": used.total_tokens, "prompt": used.prompt_tokens,
                           "completion": used.completion_tokens, "numRequests": 1}}


def as_messages(prompt: str) -> list[dict]:
    """Promptfoo sends either plain text or a JSON list of chat messages."""
    try:
        messages = json.loads(prompt)
    except json.JSONDecodeError:
        messages = None
    if isinstance(messages, list) and all(isinstance(m, dict) and "role" in m for m in messages):
        return messages
    return [{"role": "user", "content": prompt}]
