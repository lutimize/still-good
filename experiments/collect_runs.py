"""Turn saved model shifts into results/model_runs.json and results/traces/ for the demo page.

    python experiments/collect_runs.py MODEL "SUMMARY FOR THE PAGE" FOLDER...
Each folder is one `stillgood judge --model ... --shifts 1 --save FOLDER` with STILLGOOD_TRACE=FOLDER/trace.jsonl.
"""
import json
import sys
from pathlib import Path

from stillgood.episode import verify_receipt
from stillgood.world import LEVELS

model, summary, folders = sys.argv[1], sys.argv[2], [Path(f) for f in sys.argv[3:]]
out = Path("results")
(out / "traces").mkdir(parents=True, exist_ok=True)
shifts, count = [], dict.fromkeys(LEVELS, 0)
for folder in sorted(folders, key=lambda f: (list(LEVELS).index(f.name.split("-")[-1]), f.name)):
    result = json.loads(next(folder.glob("*-01.json")).read_text(encoding="utf8"))
    good, why = verify_receipt(result["receipt"])
    assert good, f"{folder}: {why}"
    level = result["receipt"]["level"]
    count[level] += 1
    spans = [json.loads(line) for line in (folder / "trace.jsonl").read_text(encoding="utf8").splitlines()]
    steps = []
    for s in spans:
        if s["parent"] is None:
            continue
        given, got = json.loads(s["attributes"]["input.value"]), json.loads(s["attributes"]["output.value"])
        if s["name"] == "model reply":
            thought = got.get("reasoning_content") or got.get("content") or ""
            calls = [f"{c['function']['name']}({c['function']['arguments']})" for c in got.get("tool_calls") or []]
            steps.append({"name": "Model", "ms": s["ms"], "text": " ".join(thought.split())[:200] or ", ".join(calls),
                          "full": "\n\n".join(filter(None, [thought, *calls]))})
        else:
            brief = got.get("error") or ", ".join(f"{k} {v}" for k, v in got.items() if k not in ("ok", "steps_left"))
            steps.append({"name": s["name"], "ms": s["ms"], "text": brief[:200],
                          "full": json.dumps(given) + "\n\n" + json.dumps(got, indent=1)})
    if not any(step["ms"] >= 1 for step in steps):  # the first run was recorded before the tracer kept times
        for step in steps:
            step["ms"] = None
    trace = f"traces/{level}-{count[level]}.json"
    (out / trace).write_text(json.dumps(steps, ensure_ascii=False) + "\n", encoding="utf8")
    root = next(s for s in spans if s["parent"] is None)
    shifts.append({"level": level, "n": count[level], "passed": result["passed"], "reward": result["reward"],
                   "violations": result["violations"], "steps": result["steps"], "minutes": round(root["ms"] / 60000, 1),
                   "lots": result["lots"], "agent_error": result["agent_error"], "trace": trace, "receipt": result["receipt"]})
(out / "model_runs.json").write_text(json.dumps({"model": model, "summary": summary, "shifts": shifts}) + "\n", encoding="utf8")
for level in LEVELS:
    mine = [s for s in shifts if s["level"] == level]
    print(level, f"{sum(s['passed'] for s in mine)}/{len(mine)} passed, mean reward {sum(s['reward'] for s in mine) / max(1, len(mine)):.2f}")
