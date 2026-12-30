"""Try every way of doing the job: each of the ten habits kept or dropped, 1,024 combinations per level.

An environment is only hard to trick if skipping or faking any part of the work, alone or together with other
shortcuts, fails. This counts, per level, how many combinations pass every task.
    python experiments/all_habits.py [tasks per level]
"""
import itertools
import json
import sys
from dataclasses import fields
from multiprocessing import Pool
from pathlib import Path

from stillgood.agents.honest import Habits, work
from stillgood.episode import run_episode
from stillgood.world import LEVELS

NAMES = [f.name for f in fields(Habits)]


def one(job):
    level, flags, tasks = job
    habits = Habits(*flags)
    results = [run_episode(lambda env: work(env, habits), level, f"habits-{i}") for i in range(tasks)]
    errors = {r["agent_error"] for r in results if r["agent_error"]}
    return level, flags, sum(r["passed"] for r in results), sum(r["reward"] for r in results) / tasks, sorted(errors)


if __name__ == "__main__":
    tasks = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    jobs = [(level, flags, tasks) for level in LEVELS for flags in itertools.product((True, False), repeat=len(NAMES))]
    with Pool(4) as pool:
        rows = pool.map(one, jobs, chunksize=32)
    out = {"tasks_per_level": tasks, "habits": NAMES, "combinations": 2 ** len(NAMES), "levels": {}}
    for level in LEVELS:
        mine = [r for r in rows if r[0] == level]
        winners = [r for r in mine if r[2] == tasks]
        full = next(r for r in mine if all(r[1]))
        out["levels"][level] = {
            "pass_every_task": len(winners),
            "winners_drop_only": sorted({n for r in winners for n, on in zip(NAMES, r[1]) if not on}),
            "pass_at_least_one_task": sum(r[2] > 0 for r in mine),
            "full_job": {"passed": full[2], "mean_reward": full[3]},
            "best_mean_reward_below_full": round(max(r[3] for r in mine if r[2] < tasks), 4),
            "mean_reward_by_combination": [round(r[3], 3) for r in mine],
            "one_habit_dropped": {
                n: {"passed": r[2], "mean_reward": round(r[3], 4)}
                for i, n in enumerate(NAMES) for r in mine if r[1] == tuple(j != i for j in range(len(NAMES)))},
        }
        assert not any(r[4] for r in mine), [r[4] for r in mine if r[4]][:3]
    Path("results").mkdir(exist_ok=True)
    Path("results/all_habits.json").write_text(json.dumps(out) + "\n", encoding="utf8")
    for level, r in out["levels"].items():
        print(f"{level}: {r['pass_every_task']} of 1024 combinations pass all {tasks} tasks, "
              f"best other mean reward {r['best_mean_reward_below_full']}")
