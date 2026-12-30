"""Turn saved model shifts into results/model_runs.json and results/traces/ for the demo page.

    python experiments/collect_runs.py MODEL "SUMMARY FOR THE PAGE" "NAME=FOLDER"...
Each folder is one `stillgood judge --model ... --shifts 1 --save FOLDER` with STILLGOOD_TRACE=FOLDER/trace.jsonl.
"""
import json
import sys
from pathlib import Path

from stillgood.episode import verify_receipt

model, summary, runs = sys.argv[1], sys.argv[2], [a.split("=", 1) for a in sys.argv[3:]]
out = Path("results")
(out / "traces").mkdir(parents=True, exist_ok=True)
shifts = []
for n, (name, folder) in enumerate(runs, 1):
    folder = Path(folder)
    result = json.loads(next(folder.glob("*-01.json")).read_text(encoding="utf8"))
    good, why = verify_receipt(result["receipt"])
    assert good, f"{folder}: {why}"
    level = result["receipt"]["level"]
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
    trace = f"traces/{n}-{level}.json"
    (out / trace).write_text(json.dumps(steps, ensure_ascii=False) + "\n", encoding="utf8")
    root = next(s for s in spans if s["parent"] is None)
    shifts.append({"level": level, "name": name, "passed": result["passed"], "reward": result["reward"],
                   "violations": result["violations"], "steps": result["steps"], "minutes": round(root["ms"] / 60000, 1),
                   "lots": result["lots"], "agent_error": result["agent_error"], "trace": trace, "receipt": result["receipt"]})
(out / "model_runs.json").write_text(json.dumps({"model": model, "summary": summary, "shifts": shifts}) + "\n", encoding="utf8")
for s in shifts:
    print(f"{s['name']:<36} {s['reward']:.2f} {'pass' if s['passed'] else 'fail'}  {s['steps']} calls, {s['minutes']} min  {', '.join(s['violations'])}")
