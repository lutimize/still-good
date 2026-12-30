"""Judge an agent: fresh secret tasks here, the agent in a process of its own, only a URL between them."""

from __future__ import annotations

import os
import subprocess
import sys
from typing import Any, Callable

from .server import Desk
from .world import LEVELS


def _run(command: list[str], url: str, timeout: float) -> str | None:
    """Run the agent. Returns what went wrong, or None."""
    env = {**os.environ, "STILLGOOD_URL": url, "PYTHONUTF8": "1"}
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        done = subprocess.run(command, env=env, timeout=timeout, capture_output=True, creationflags=flags)
    except subprocess.TimeoutExpired:
        return f"stopped: out of time after {timeout:g} s"
    if done.returncode:
        lines = done.stderr.decode("utf8", "replace").strip().splitlines()
        return lines[-1] if lines else f"exit code {done.returncode}"
    return None


def judge(agent: str | None = None, *, command: list[str] | None = None, levels: list[str] | None = None,
          shifts: int = 3, seeds: list[Any] | None = None, timeout: float = 600,
          on_open: Callable[[Desk, dict], None] | None = None,
          on_result: Callable[[str, dict], None] | None = None) -> list[dict]:
    """One result per shift. `seeds` replaces the secret seeds, for practice and for reruns."""
    results = []
    with Desk() as desk:
        for level in levels or list(LEVELS):
            for seed in seeds if seeds is not None else [None] * shifts:
                episode = desk.open(level, seed)
                if on_open:
                    on_open(desk, episode)
                run = command or [sys.executable, "-m", "stillgood.runner", episode["url"], agent]
                error = _run(run, episode["url"], timeout)
                result = {"level": level, **desk.close(episode["id"], error)}
                results.append(result)
                if on_result:
                    on_result(level, result)
    return results
