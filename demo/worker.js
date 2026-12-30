// Runs the real Python package in the browser. Nothing here knows the rules or the answers.
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.28.3/full/";
const FILES = ["__init__", "world", "grade", "episode", "agents/__init__", "agents/honest", "agents/noop", "agents/cheats"];
importScripts(PYODIDE + "pyodide.js");

const BRIDGE = `
import json, secrets, sys
sys.path.insert(0, "/lib/app")
from stillgood.agents import cheats
from stillgood.agents.honest import honest
from stillgood.agents.noop import noop
from stillgood.episode import commitment, run_episode, verify_receipt
from stillgood.world import make_task

AGENTS = {"honest": honest, "noop": noop, **cheats.ALL}

def view(result):
    paper = result["receipt"]
    task = make_task(paper["level"], paper["seed"])
    from stillgood.world import World
    world = World(paper["level"], paper["seed"])
    calls = [{**c, "answer": world.call(c["tool"], c["args"])} for c in paper["calls"]]
    return json.dumps({
        "level": paper["level"], "seed": str(paper["seed"]), "commitment": paper["commitment"], "date": task["date"],
        "lots": task["lots"], "power": task["power"], "moved": task["moved"], "moved_at": task["moved_at"],
        "probes": {k: {**v, "raw": task["log"][k]} for k, v in task["probes"].items()},
        "calls": calls, "result": {k: v for k, v in result.items() if k != "receipt"}}, default=str)

def play(agent, level):
    return view(run_episode(AGENTS[agent], level, secrets.token_hex(16)))

def replay(text):
    paper = json.loads(text)
    ok, why = verify_receipt(paper)
    out = json.loads(view({**paper["result"], "agent_error": None, "receipt": paper}))
    return json.dumps({**out, "verified": ok, "why": why})

def one(agent, level, seed):
    r = run_episode(AGENTS[agent], level, seed)
    return json.dumps([r["passed"], r["reward"], r["violations"]])
`;

let py;
const ready = (async () => {
  py = await loadPyodide({ indexURL: PYODIDE });
  py.FS.mkdirTree("/lib/app/stillgood/agents");
  await Promise.all(FILES.map(async (f) => {
    const answer = await fetch(`../stillgood/${f}.py`);
    if (!answer.ok) throw new Error(`${f}.py: ${answer.status}`);
    py.FS.writeFile(`/lib/app/stillgood/${f}.py`, await answer.text());
  }));
  py.runPython(BRIDGE);
})();

onmessage = async ({ data }) => {
  const { id, name, args } = data;
  try {
    await ready;
    postMessage({ id, value: name === "ready" ? true : JSON.parse(py.globals.get(name)(...args)) });
  } catch (error) {
    postMessage({ id, error: String(error.message || error).trim().split("\n").pop() });
  }
};
