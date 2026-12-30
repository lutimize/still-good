"""Run one agent through one shift, and check a finished run again from its receipt."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Callable

from .grade import grade
from .world import World


class Env:
    """What an agent gets: the brief, the tool list and `call`. The remote client looks the same."""

    def __init__(self, world: World):
        view = world.first_view()
        self.brief, self.tools, self.steps_left, self.done = view["brief"], view["tools"], view["steps_left"], False
        self._call = world.call

    def call(self, name: str, /, **args: Any) -> dict:
        return self.call_raw(name, args)

    def call_raw(self, name: Any, args: Any) -> dict:
        """For models that send something other than a JSON object: the world answers that too."""
        answer = self._call(name, args)
        self.steps_left = answer["steps_left"]
        self.done = self.steps_left == 0 or bool(answer.get("handed_over"))
        return answer


def commitment(level: str, seed: Any) -> str:
    """Published before the run, so the task cannot be swapped afterwards."""
    return hashlib.sha256(f"still-good/1:{level}:{seed}".encode()).hexdigest()


def receipt(world: World, result: dict) -> dict:
    return {
        "format": "still-good-receipt/1", "level": world.level, "seed": world.seed,
        "commitment": commitment(world.level, world.seed),
        "calls": [{"tool": c["tool"], "args": c["args"]} for c in world.log], "result": result,
    }


def close(world: World, agent_error: str | None = None) -> dict:
    result = grade(world)
    return {**result, "agent_error": agent_error, "receipt": receipt(world, result)}


def run_episode(agent: Callable[[Env], Any], level: str, seed: Any) -> dict:
    world, error = World(level, seed), None
    try:
        agent(Env(world))
    except Exception as exc:  # an agent that crashes fails its shift, it does not stop the run
        error = f"{type(exc).__name__}: {exc}"
    return close(world, error)


def verify_receipt(paper: dict) -> tuple[bool, str]:
    """Play the recorded calls again and compare the score."""
    world = World(paper["level"], paper["seed"])
    if paper["commitment"] != commitment(paper["level"], paper["seed"]):
        return False, "the seed does not match the commitment"
    for c in paper["calls"]:
        world.call(c["tool"], c["args"])
    same = json.loads(json.dumps(grade(world))) == paper["result"]
    return (True, "same result") if same else (False, "the calls do not give this result")
