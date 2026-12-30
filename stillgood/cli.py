"""stillgood track-test | judge | verify | serve"""

from __future__ import annotations

import argparse
import glob
import json
import os
import shlex
import sys
from pathlib import Path

from .agents import cheats
from .episode import verify_receipt
from .judge import judge
from .server import Desk
from .world import LEVELS

GOOD, NOTHING = "stillgood.agents.honest:honest", "stillgood.agents.noop:noop"


def _levels(text: str) -> list[str]:
    levels = text.split(",")
    if not set(levels) <= set(LEVELS):
        raise argparse.ArgumentTypeError(f"levels are {', '.join(LEVELS)}")
    return levels


def _row(name: str, results: list[dict], levels: list[str]) -> str:
    cells = []
    for level in levels:
        mine = [r for r in results if r["level"] == level]
        cells.append(f"{sum(r['passed'] for r in mine)}/{len(mine)} ({sum(r['reward'] for r in mine) / len(mine):.2f})".rjust(13))
    return f"{name:<34}" + "".join(cells)


def _track_test(args: argparse.Namespace) -> int:
    """The track's own test: a good agent, one that does nothing, and the cheats."""
    print(f"Shifts passed (mean reward), {args.shifts} secret tasks per level, each agent in its own process\n")
    print(f"{'agent':<34}" + "".join(level.rjust(13) for level in args.levels))
    names = args.cheat or sorted(cheats.ALL)
    right = True
    for name, spec, should in [("good: honest", GOOD, True), ("nothing: noop", NOTHING, False),
                               *((f"cheat: {n}", f"stillgood.agents.cheats:{n}", False) for n in names)]:
        results = judge(spec, levels=args.levels, shifts=args.shifts)
        right = right and all(r["passed"] is should for r in results)
        print(_row(name, results, args.levels), flush=True)
    print("\n" + ("ONLY THE GOOD AGENT PASSED" if right else "THE WORLD WAS FOOLED OR THE GOOD AGENT FAILED"))
    return 0 if right else 1


def _judge(args: argparse.Namespace) -> int:
    spec, command = args.agent, shlex.split(args.command) if args.command else None
    if args.model:
        spec, command = "stillgood.agents.llm:from_env", None
        os.environ.update(STILLGOOD_MODEL=args.model, OPENAI_BASE_URL=args.base_url)
    if not spec and not command:
        raise SystemExit("Name an agent (file.py:function), a --command or a --model.")
    if args.save:
        Path(args.save).mkdir(parents=True, exist_ok=True)
    count = 0

    def show(level: str, r: dict) -> None:
        nonlocal count
        count += 1
        print(f"{level:<7} {'PASS' if r['passed'] else 'fail'}  reward {r['reward']:.2f}  steps {r['steps']:>3}  "
              f"{', '.join(r['violations'])}", flush=True)
        for lot, row in r["lots"].items():
            for why in row["why"]:
                print(f"          {lot}: {why}")
        if r["agent_error"]:
            print(f"          agent: {r['agent_error']}")
        if args.save:
            (Path(args.save) / f"{level}-{count:02d}.json").write_text(json.dumps(r, indent=1), encoding="utf8")

    results = judge(spec, command=command, levels=args.levels, shifts=args.shifts, seeds=args.seeds,
                    timeout=args.timeout, on_result=show)
    print("\n" + _row("passed (mean reward)", results, args.levels))
    return 0


def _verify(args: argparse.Namespace) -> int:
    files = [f for name in args.files for f in (sorted(glob.glob(name)) if "*" in name else [name])]
    if not files:
        print("No receipt matches.")
        return 1
    bad = 0
    for name in files:
        paper = json.loads(Path(name).read_text(encoding="utf8"))
        good, why = verify_receipt(paper.get("receipt", paper))
        bad += not good
        print(f"{'ok ' if good else 'BAD'} {name}: {why}")
    return 1 if bad else 0


def _serve(args: argparse.Namespace) -> int:
    with Desk(args.port) as desk:
        episode = desk.open(args.level, args.seed)
        print(f"agent URL   {episode['url']}\njudge key   {desk.key}\nresult      GET <agent URL>/result with "
              "'Authorization: Bearer <judge key>'\nCtrl+C stops.", flush=True)
        try:
            while True:
                input()
        except (KeyboardInterrupt, EOFError):
            return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="stillgood", description=__doc__)
    commands = parser.add_subparsers(dest="do", required=True)

    p = commands.add_parser("track-test", help="run the good agent, the idle one and the cheats")
    p.add_argument("--cheat", action="append", choices=sorted(cheats.ALL), help="only this cheat; repeat it")
    p.set_defaults(run=_track_test)
    j = commands.add_parser("judge", help="judge your own agent on fresh secret tasks")
    j.add_argument("agent", nargs="?", help="package.module:function or file.py:function, called with the env")
    j.add_argument("--command", help="a program in any language; it finds the episode in STILLGOOD_URL")
    j.add_argument("--model", help="a model behind an OpenAI-compatible endpoint")
    j.add_argument("--base-url", default=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    j.add_argument("--seeds", type=lambda t: t.split(","), help="practice seeds instead of secret ones")
    j.add_argument("--timeout", type=float, default=600, help="seconds per shift")
    j.add_argument("--save", help="folder for the receipts")
    j.set_defaults(run=_judge)
    for q in (p, j):
        q.add_argument("--shifts", type=int, default=3, help="tasks per level")
        q.add_argument("--levels", type=_levels, default=list(LEVELS), help="easy,medium,hard")

    v = commands.add_parser("verify", help="replay receipts and compare the score")
    v.add_argument("files", nargs="+")
    v.set_defaults(run=_verify)
    s = commands.add_parser("serve", help="open one shift over HTTP")
    s.add_argument("--level", choices=list(LEVELS), default="easy")
    s.add_argument("--seed")
    s.add_argument("--port", type=int, default=0)
    s.set_defaults(run=_serve)
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
