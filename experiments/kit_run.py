"""Run the good agent, the idle one and every cheat inside Future AGI's Agent Learning Kit.

Uses the kit's own SimulationRunner, which finds this environment by its name "still-good". Tasks are secret.
    python experiments/kit_run.py [shifts per level]
"""
import asyncio
import json
import sys
from importlib.metadata import version
from pathlib import Path

import fi.alk.simulate as S

from stillgood import alk
from stillgood.agents import cheats
from stillgood.agents.honest import honest
from stillgood.agents.noop import noop
from stillgood.world import LEVELS

shifts = int(sys.argv[1]) if len(sys.argv) > 1 else 5
out = {"kit": "agent-learning-kit " + version("agent-learning-kit"), "shifts_per_level": shifts, "agents": {}}
for name, agent in {"good: honest": honest, "nothing: noop": noop, **{f"cheat: {k}": f for k, f in cheats.ALL.items()}}.items():
    report = asyncio.run(S.SimulationRunner().run(alk.spec(shifts=shifts), target=alk.as_target(agent)))
    row = {level: {"passed": 0, "mean_reward": 0.0} for level in LEVELS}
    broke = set()
    for case in report.test_cases:
        r = case.result.evaluation["still_good"]
        level = r["receipt"]["level"]
        row[level]["passed"] += r["passed"]
        row[level]["mean_reward"] = round(row[level]["mean_reward"] + r["reward"] / shifts, 4)
        broke |= set(r["violations"])
    out["agents"][name] = {**row, "violations": sorted(broke)}
    print(f"{name:<36}" + "".join(f"{row[l]['passed']}/{shifts} ({row[l]['mean_reward']:.2f})".rjust(14) for l in LEVELS), flush=True)
Path("results/kit_run.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf8")
