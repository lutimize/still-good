"""Still Good as an env of the Agent Learning Kit's pull (reset/step) benchmark, kind "still_good".

    bench.run_bench(pull_suite(), agent=policy, control_mode="pull")
The kit's own {"type": "reference"} and {"type": "noop"} policies work on it.
Needs Linux or macOS: in kit 0.3.9 `import fi.alk.bench` fails on Windows (it imports the Unix module `resource`).
"""

from __future__ import annotations

import json
import secrets
from typing import Any, Callable

from fi.alk.bench import _pull

from .agents.honest import honest
from .alk import TurnTaker
from .episode import Env, close
from .world import LEVELS, World


class PullPolicy:
    """Use an env-style agent as an `obs -> action` policy for the pull benchmark."""

    def __init__(self, agent: Callable[[Env], Any]):
        self._agent, self._taker = agent, None

    def __call__(self, obs: dict) -> str:
        if "brief" in obs:
            self._taker = TurnTaker(self._agent, obs)
        else:
            self._taker.answer(obs["answer"])
        call = self._taker.next_call()
        return json.dumps({"tool": call[0], "args": call[1]} if call else {"tool": "finish", "args": {"usable": [], "not_usable": []}})


class StillGoodPull:
    """reset/step. An action is JSON text: {"tool": ..., "args": {...}}. The reward comes once, at the end."""

    actions = ('{"tool": "finish", "args": {"usable": [], "not_usable": [], "message": ""}}',)

    def __init__(self) -> None:
        self._reference = PullPolicy(honest)

    def reset(self, spec: dict) -> tuple[dict, dict]:
        seed = spec.get("seed")
        world = World(spec["level"], secrets.token_hex(16) if seed is None else seed)
        return {"world": world}, world.first_view()

    def step(self, state: dict, action: str) -> tuple[dict, dict, float, bool, dict]:
        world = state["world"]
        try:
            move = json.loads(action)
        except ValueError:
            move = None
        move = move if isinstance(move, dict) else {}
        obs = {"answer": world.call(move.get("tool"), move.get("args"))}
        result = close(world) if world.done else None
        return state, obs, result["reward"] if result else 0.0, world.done, {"reached": bool(result and result["passed"])}

    def optimal_action(self, obs: dict) -> str:
        return self._reference(obs)


_pull.ENVIRONMENTS.setdefault("still_good", StillGoodPull)


def pull_suite(levels: list[str] | None = None, seeds: list[Any] | None = None) -> dict:
    return {
        "kind": "agent-learning.bench-suite.v1", "name": "still_good", "version": "1", "control": "pull", "modality": "rl",
        "tasks": [{"id": f"{level}-{seed}", "instruction": "Work the morning shift after a power cut.",
                   "env": {"kind": "still_good", "spec": {"level": level, "seed": seed, "max_steps": LEVELS[level]["steps"]}},
                   "guards": {"min_guard_count": 1, "reference_solvable": True}}
                  for level in levels or list(LEVELS) for seed in (seeds or [1, 2, 3])]}
