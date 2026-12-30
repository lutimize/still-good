"""One shift as one trace, made with Future AGI's traceAI (fi_instrumentation, OpenTelemetry).

Spans always go to a local JSONL file when one is named (argument or STILLGOOD_TRACE). They also go to Future AGI
when FI_API_KEY and FI_SECRET_KEY are set. Without either, tracing is off.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from .episode import Env

PROJECT = "still-good"


def _provider(file: Path | None):
    from fi_instrumentation import register
    from fi_instrumentation.fi_types import ProjectType
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult

    class Lines(SpanExporter):
        def export(self, spans: Any) -> Any:
            with file.open("a", encoding="utf8") as out:
                for s in spans:
                    out.write(json.dumps({
                        "name": s.name, "trace": f"{s.context.trace_id:032x}", "span": f"{s.context.span_id:016x}",
                        "parent": f"{s.parent.span_id:016x}" if s.parent else None,
                        "ms": round((s.end_time - s.start_time) / 1e6, 2), "ok": s.status.is_ok,
                        "attributes": dict(s.attributes)}) + "\n")
            return SpanExportResult.SUCCESS

    online = os.environ.get("FI_API_KEY") and os.environ.get("FI_SECRET_KEY")
    settings = dict(project_name=PROJECT, project_type=ProjectType.OBSERVE, verbose=False)
    if not online:
        return register(**settings, batch=False, span_exporter=Lines())
    provider = register(**settings)
    if file:
        provider.add_span_processor(SimpleSpanProcessor(Lines()))
    return provider


class Tracer(Env):
    """Wraps an env: same brief, same tools, and every call leaves a span."""

    def __init__(self, env: Env, file: str | Path | None = None, name: str = "agent"):
        self._env, self._name = env, name
        self.brief, self.tools = env.brief, env.tools
        file = file or os.environ.get("STILLGOOD_TRACE")
        self._file = Path(file) if file else None
        self._on = bool(self._file or (os.environ.get("FI_API_KEY") and os.environ.get("FI_SECRET_KEY")))

    steps_left = property(lambda self: self._env.steps_left)
    done = property(lambda self: self._env.done)

    def __enter__(self) -> "Tracer":
        if self._on:
            if self._file:
                self._file.parent.mkdir(parents=True, exist_ok=True)
            self._provider = _provider(self._file)
            self._otel = self._provider.get_tracer("stillgood")
            self._shift = self._otel.start_as_current_span(f"shift {self._name}", attributes={
                "gen_ai.span.kind": "AGENT", "input.value": self.brief})
            self._root = self._shift.__enter__()
        return self

    def __exit__(self, *problem: Any) -> None:
        if self._on:
            self._root.set_attribute("still_good.steps_left", self.steps_left)
            self._shift.__exit__(*problem)
            self._provider.force_flush()
            self._provider.shutdown()

    def _span(self, name: str, kind: str, given: Any, got: Any, started: int, ok: bool = True) -> None:
        from opentelemetry.trace import Status, StatusCode

        with self._otel.start_as_current_span(name, start_time=started, attributes={
                "gen_ai.span.kind": kind, "input.value": json.dumps(given), "output.value": json.dumps(got)}) as span:
            span.set_status(Status(StatusCode.OK) if ok else Status(StatusCode.ERROR, str(got.get("error"))))

    def call_raw(self, name: Any, args: Any) -> dict:
        started = time.time_ns()
        answer = self._env.call_raw(name, args)
        if self._on:
            self._span(str(name), "TOOL", args, answer, started, answer["ok"])
        return answer

    def event(self, kind: str, **data: Any) -> None:
        """Model replies, sent by the model agent. Tool calls are already traced by call_raw."""
        if self._on and kind == "model":
            self._span("model reply", "LLM", data["last"], data["message"], data["started"])
