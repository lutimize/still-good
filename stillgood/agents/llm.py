"""A plain tool-calling loop around any OpenAI-compatible chat endpoint.

Two things were added after reading traces, and neither knows the answers:
- add_days, because the model counted days wrong in its head.
- one review: the first finish is held and the model is asked to go through its records again, because it released a
  lot that had been at -0.8 C under a sheet that says "below 0.0 C: discard". The first wording came back as an
  error, and the next trace showed the model hunting for a mistake in its call instead of in its records.
  It did not cure gpt-oss-20b of that mistake, see the README."""

from __future__ import annotations

import json
import os
import time
import urllib.request
from datetime import date, timedelta
from typing import Any, Callable

ADD_DAYS = {"type": "function", "function": {
    "name": "add_days", "description": "Calendar help: the date that many days after a date. Costs no tool call of the shift. "
    "Use it instead of counting in your head.",
    "parameters": {"type": "object", "properties": {"date": {"type": "string", "description": "YYYY-MM-DD"},
                                                    "days": {"type": "integer"}}, "required": ["date", "days"]}}}
REVIEW = ("Your call was fine, it is only held for one last check. For every lot, look its numbers up again with the tools "
          "(measure, read_card, read_sheet) and compare them with your record. Write the warmest and the coldest number next to "
          "each rule of the sheet, from the first rule down. Check that both readings come from a place and time where the lot "
          "really was. Correct what is wrong, then call finish again.")
REMINDER = "Nobody reads this chat. Use the tools to do the work, and call finish when every lot is done."


def _add_days(args: Any) -> dict:
    try:
        return {"ok": True, "date": (date.fromisoformat(args["date"]) + timedelta(days=args["days"])).isoformat()}
    except (KeyError, TypeError, ValueError, OverflowError):
        return {"ok": False, "error": "Give date as YYYY-MM-DD and days as a whole number."}


class ModelAgent:
    def __init__(self, model: str, base_url: str, api_key: str = "", *, on_event: Callable[..., None] | None = None,
                 max_tokens: int = 4096, extra: dict | None = None):
        self.model, self.base_url, self.api_key = model, base_url.rstrip("/"), api_key
        self.on_event, self.max_tokens, self.extra = on_event or (lambda *a, **k: None), max_tokens, extra or {}
        self.usage = {"prompt_tokens": 0, "completion_tokens": 0, "requests": 0}

    def _chat(self, messages: list, tools: list) -> dict:
        body = {"model": self.model, "messages": messages, "tools": tools, "max_tokens": self.max_tokens,
                "temperature": 0.2, **self.extra}
        request = urllib.request.Request(
            self.base_url + "/chat/completions", data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"})
        with urllib.request.urlopen(request, timeout=900) as answer:
            reply = json.load(answer)
        for key in ("prompt_tokens", "completion_tokens"):
            self.usage[key] += (reply.get("usage") or {}).get(key, 0)
        self.usage["requests"] += 1
        return reply["choices"][0]["message"]

    def __call__(self, env: Any) -> None:
        messages = [{"role": "system", "content": env.brief}, {"role": "user", "content": "Start your shift."}]
        quiet, reviewed = 0, False
        while not env.done and quiet < 4:
            started = time.time_ns()
            message = self._chat(messages, [*env.tools, ADD_DAYS])
            self.on_event("model", message=message, last=messages[-1], started=started)
            messages.append({k: v for k, v in message.items() if v is not None or k == "content"})
            calls = message.get("tool_calls") or []
            quiet = 0 if calls else quiet + 1
            if not calls:
                messages.append({"role": "user", "content": REMINDER})
            for call in calls:
                name, raw = call["function"]["name"], call["function"].get("arguments") or "{}"
                try:
                    args = json.loads(raw) if isinstance(raw, str) else raw
                except ValueError:
                    args = raw
                if name == "add_days":
                    answer = _add_days(args)
                elif name == "finish" and not reviewed:
                    answer, reviewed = {"ok": True, "handed_over": False, "last_check": REVIEW}, True
                else:
                    answer = env.call_raw(name, args)
                messages.append({"role": "tool", "tool_call_id": call.get("id", ""), "content": json.dumps(answer)})


def from_env(env: Any) -> None:
    """Entry point for the judge. Reads OPENAI_BASE_URL, OPENAI_API_KEY and STILLGOOD_MODEL."""
    from ..trace import Tracer

    with Tracer(env) as traced:
        ModelAgent(os.environ["STILLGOOD_MODEL"], os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
                   os.environ.get("OPENAI_API_KEY", ""), on_event=traced.event,
                   extra=json.loads(os.environ.get("STILLGOOD_MODEL_EXTRA", "{}")))(traced)
