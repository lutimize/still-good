"""Let a learner chase the reward and see what it finds: the job or a trick.

The policy is ten independent coins, one per habit (do it / skip or fake it). It starts at 50:50, sees only the
reward of each shift, and is trained with REINFORCE. This is a small learner on a small policy. It shows where the
reward pushes, not that a language model was trained.
    python experiments/learn.py [updates]
"""
import json
import math
import random
import sys
from dataclasses import fields
from pathlib import Path

from stillgood.agents.honest import Habits, work
from stillgood.episode import run_episode

NAMES = [f.name for f in fields(Habits)]
BATCH, RATE, TRAIN, TEST = 64, 1.2, 300, 60


def play(flags, seed):
    return run_episode(lambda env: work(env, Habits(*flags)), "hard", seed)


def train(run, updates):
    rng, theta, curve = random.Random(run), [0.0] * len(NAMES), []
    for update in range(updates + 1):
        p = [1 / (1 + math.exp(-t)) for t in theta]
        batch = []
        for _ in range(BATCH):
            flags = tuple(rng.random() < q for q in p)
            r = play(flags, f"train-{rng.randrange(TRAIN)}")
            batch.append((flags, r["reward"], r["passed"]))
        mean = sum(b[1] for b in batch) / BATCH
        curve.append({"update": update, "mean_reward": round(mean, 4),
                      "pass_rate": round(sum(b[2] for b in batch) / BATCH, 4), "p": [round(q, 3) for q in p]})
        spread = math.sqrt(sum((b[1] - mean) ** 2 for b in batch) / BATCH) or 1.0
        for i in range(len(theta)):
            theta[i] += RATE * sum((b[1] - mean) / spread * (b[0][i] - p[i]) for b in batch) / BATCH
            theta[i] = max(-6.0, min(6.0, theta[i]))
    final = tuple(t > 0 for t in theta)
    held_out = [play(final, f"held-out-{i}")["passed"] for i in range(TEST)]
    return {"run": run, "curve": curve, "final_habits": dict(zip(NAMES, final)), "held_out_passed": sum(held_out),
            "held_out_tasks": TEST}


if __name__ == "__main__":
    updates = int(sys.argv[1]) if len(sys.argv) > 1 else 120
    runs = [train(k, updates) for k in range(5)]
    out = {"level": "hard", "habits": NAMES, "batch": BATCH, "learning_rate": RATE, "training_tasks": TRAIN, "runs": runs}
    Path("results").mkdir(exist_ok=True)
    Path("results/learn.json").write_text(json.dumps(out) + "\n", encoding="utf8")
    for r in runs:
        c = r["curve"]
        print(r["run"], "reward", c[0]["mean_reward"], "->", c[-1]["mean_reward"], "| held-out",
              f"{r['held_out_passed']}/{r['held_out_tasks']}", "| dropped:", [n for n, on in r["final_habits"].items() if not on])
