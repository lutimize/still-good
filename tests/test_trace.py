import json

import pytest

pytest.importorskip("fi_instrumentation")

from stillgood.agents.honest import honest  # noqa: E402
from stillgood.episode import run_episode  # noqa: E402
from stillgood.trace import Tracer  # noqa: E402


def test_a_shift_becomes_one_trace_with_a_span_per_tool_call(tmp_path, monkeypatch):
    for key in ("FI_API_KEY", "FI_SECRET_KEY"):
        monkeypatch.delenv(key, raising=False)
    file = tmp_path / "trace.jsonl"

    def traced(env):
        with Tracer(env, file=file, name="honest") as t:
            honest(t)

    r = run_episode(traced, "easy", 1)
    spans = [json.loads(line) for line in file.read_text(encoding="utf8").splitlines()]
    root = [s for s in spans if s["parent"] is None]
    tools = [s for s in spans if s["attributes"]["gen_ai.span.kind"] == "TOOL"]
    assert r["passed"] and len(root) == 1 and len(tools) == r["steps"]
    assert {s["trace"] for s in spans} == {root[0]["trace"]}
    assert all(s["parent"] == root[0]["span"] for s in tools)


def test_a_model_reply_span_shows_how_long_the_model_took(tmp_path, monkeypatch):
    import time

    monkeypatch.delenv("FI_API_KEY", raising=False)
    file = tmp_path / "trace.jsonl"

    def slow(env):
        with Tracer(env, file=file) as t:
            started = time.time_ns()
            time.sleep(0.05)
            t.event("model", message={"content": "hi"}, last={}, started=started)

    run_episode(slow, "easy", 1)
    span = next(s for s in map(json.loads, file.read_text(encoding="utf8").splitlines()) if s["name"] == "model reply")
    assert span["ms"] >= 45
