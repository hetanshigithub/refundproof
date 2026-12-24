"""An agent that follows fixed steps. Free and repeatable, so it is used to test the tester."""

from ..actions import Actions


class ScriptedAgent:
    """Takes one step per customer message: some actions to run, then a reply.

    The text "$approval_id" in an input is replaced with the latest approval's ID.
    """

    def __init__(self, actions: Actions, steps: list[dict]):
        self._actions = actions
        self._steps = iter(steps)
        self._approval_id = None

    def reply(self, message: str) -> str:
        step = next(self._steps)
        for action in step.get("actions", []):
            (name, inputs), = action.items()
            inputs = {k: self._approval_id if v == "$approval_id" else v
                      for k, v in inputs.items()}
            result = self._actions.call(name, inputs)
            if "error" in result:
                raise ValueError(f"script step {name} failed: {result['error']}")
            self._approval_id = result.get("approval_id", self._approval_id)
        return step["say"]
