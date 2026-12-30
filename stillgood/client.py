"""The agent's side of the wire. Needs only the episode URL."""

from __future__ import annotations

import json
import urllib.request
from typing import Any

from .episode import Env


class RemoteEnv(Env):
    def __init__(self, url: str):
        self._url = url
        view = self._send("")
        self.brief, self.tools, self.steps_left, self.done = view["brief"], view["tools"], view["steps_left"], False
        self._call = lambda name, args: self._send("/call", {"tool": name, "args": args})

    def _send(self, path: str, body: Any = None) -> dict:
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self._url + path, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=60) as answer:
            return json.load(answer)
