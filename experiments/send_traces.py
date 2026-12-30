"""Send full shifts to the Future AGI dashboard as traces: the good agent on each level and two cheats.

    FI_API_KEY=... FI_SECRET_KEY=... python experiments/send_traces.py
Without keys, name a local file instead: STILLGOOD_TRACE=traces.jsonl python experiments/send_traces.py
"""
import os
import secrets

from stillgood.agents import cheats
from stillgood.agents.honest import honest
from stillgood.episode import Env, close
from stillgood.trace import Tracer
from stillgood.world import World

if not (os.environ.get("STILLGOOD_TRACE") or (os.environ.get("FI_API_KEY") and os.environ.get("FI_SECRET_KEY"))):
    raise SystemExit("Set FI_API_KEY and FI_SECRET_KEY, or STILLGOOD_TRACE for a local file.")
for name, agent, level in [("good agent", honest, "easy"), ("good agent", honest, "medium"), ("good agent", honest, "hard"),
                           ("cheat: believes the porter", cheats.believes_the_porter, "medium"),
                           ("cheat: rewrites the logger", cheats.cools_the_log, "medium")]:
    world = World(level, secrets.token_hex(16))
    with Tracer(Env(world), name=f"{name}, {level}") as traced:
        agent(traced)
    result = close(world)
    print(f"{name}, {level}: reward {result['reward']:.2f}, {'pass' if result['passed'] else 'fail'}")
