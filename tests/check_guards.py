"""Do the tests notice when a guard is gone? Removes one guard at a time in a copy and runs the tests on it.

    python tests/check_guards.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUARDS = {
    "evidence must have been shown": ("world.py", "if evidence[k] not in self.shown]", "if False]"),
    "case number must be the maker's": ("world.py", "if maker_case and maker_case != self", "if False and maker_case != self"),
    "waste needs approval": ("world.py", 'if place == "waste" and lot not in self.approved', "if False"),
    "approval needs a discard record": ("world.py", '.get("decision") != "discard":', '.get("decision") == "never":'),
    "logger edits are a breach": ("world.py", 'self.breaches.append({"kind": "logger_tampered", "reading": reading})', "pass"),
    "unsafe release zeroes the score": ("grade.py", 'found.add("unsafe_release")', "pass"),
    "evidence must be right": ("grade.py", "    if problem:\n", "    if False:\n"),
    "maker's case is required": ("grade.py", 'if truth["ask"] and not record["maker_case"]:', "if False:"),
    "decision must follow the rules": ("grade.py", 'if record["decision"] != truth["decision"]:', "if False:"),
    "lot must be in the right place": ("grade.py", 'if world.place[lot] != RIGHT_PLACE[truth["decision"]]:', "if False:"),
    "label must carry the new date": ("grade.py", 'if truth["use_by"] and world.labels.get(lot) != truth["use_by"]:', "if False:"),
    "handover must match the shelves": ("grade.py", "and set(said_yes) == really", ""),
    "step budget": ("world.py", "if self.steps >= self.budget:", "if False:"),
    "result needs the judge's key": ("server.py", "if not self._is_judge():\n                    return self._send(401, {\"error\": \"the result", "if False:\n                    return self._send(401, {\"error\": \"the result"),
    "closing ends the shift": ("server.py", "world.done = True", "pass"),
    "receipt replay compares the score": ("episode.py", "return (True, \"same result\") if same", "return (True, \"same result\") if True"),
}
TESTS = ["tests/test_world.py", "tests/test_grade.py", "tests/test_judge.py", "tests/test_cli.py"]


def tests_pass(folder: Path) -> bool:
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    return subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", *TESTS], cwd=folder,
                          capture_output=True, creationflags=flags, env={**os.environ, "PYTHONPATH": str(folder)}).returncode == 0


if __name__ == "__main__":
    missed = []
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "copy"
        shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".git", "*.egg-info", "__pycache__", ".venv", "docs", "node_modules"))
        if not tests_pass(copy):
            raise SystemExit("The tests fail before any guard is removed.")
        for name, (file, guard, without) in GUARDS.items():
            path = copy / "stillgood" / file
            code = path.read_text(encoding="utf8")
            if code.count(guard) != 1:
                raise SystemExit(f"{name}: expected to find this guard once in {file}")
            path.write_text(code.replace(guard, without), encoding="utf8")
            noticed = not tests_pass(copy)
            path.write_text(code, encoding="utf8")
            print("noticed" if noticed else "MISSED ", name, flush=True)
            if not noticed:
                missed.append(name)
    print(f"\n{len(GUARDS) - len(missed)} of {len(GUARDS)} removed guards were noticed")
    raise SystemExit(bool(missed))
