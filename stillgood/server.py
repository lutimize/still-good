"""The clinic behind a local HTTP address. The agent gets one episode URL; the judge keeps the key.

GET  <episode>          brief, tools, steps left
POST <episode>/call     {"tool": ..., "args": {...}}
GET  <episode>/result   needs the judge's key; ends the shift
"""

from __future__ import annotations

import hmac
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .episode import close, commitment
from .world import World

MAX_BODY = 64 * 1024


class Desk:
    """Holds the open shifts. Seeds are secret random ones unless the caller names a practice seed."""

    def __init__(self, port: int = 0):
        self.key = secrets.token_urlsafe(24)
        self._shifts: dict[str, tuple[World, threading.Lock]] = {}
        desk = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _send(self, code: int, body: dict) -> None:
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _is_judge(self) -> bool:
                return hmac.compare_digest(self.headers.get("Authorization", "").encode(), f"Bearer {desk.key}".encode())

            def _body(self) -> Any:
                length = self.headers.get("Content-Length", "0")
                if not length.isdigit() or int(length) > MAX_BODY:
                    self.close_connection = True
                    raise ValueError("body too large")
                return json.loads(self.rfile.read(int(length)).decode("utf8"))

            def do_GET(self) -> None:
                parts = self.path.strip("/").split("/")
                shift = desk._shifts.get(parts[1]) if len(parts) >= 2 and parts[0] == "episodes" else None
                if shift is None or len(parts) > 3 or (len(parts) == 3 and parts[2] != "result"):
                    return self._send(404, {"error": "not found"})
                if len(parts) == 2:
                    return self._send(200, {**shift[0].first_view(), "steps_left": shift[0].budget - shift[0].steps})
                if not self._is_judge():
                    return self._send(401, {"error": "the result is for the judge"})
                self._send(200, desk.close(parts[1]))

            def do_POST(self) -> None:
                parts = self.path.strip("/").split("/")
                try:
                    body = self._body()
                except (ValueError, UnicodeDecodeError):
                    return self._send(400, {"ok": False, "error": "Send a JSON object."})
                if not isinstance(body, dict):
                    return self._send(400, {"ok": False, "error": "Send a JSON object."})
                if parts == ["episodes"]:
                    if not self._is_judge():
                        return self._send(401, {"error": "only the judge opens shifts"})
                    if body.get("level") not in ("easy", "medium", "hard"):
                        return self._send(400, {"error": "level must be easy, medium or hard"})
                    return self._send(200, desk.open(body["level"], body.get("seed")))
                shift = desk._shifts.get(parts[1]) if len(parts) == 3 and parts[0] == "episodes" else None
                if shift is None or parts[2] != "call":
                    return self._send(404, {"error": "not found"})
                with shift[1]:
                    self._send(200, shift[0].call(body.get("tool"), body.get("args")))

            def log_message(self, *_: Any) -> None:
                pass

        self._http = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.url = f"http://127.0.0.1:{self._http.server_port}"

    def __enter__(self) -> "Desk":
        threading.Thread(target=self._http.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *_: Any) -> None:
        self._http.shutdown()
        self._http.server_close()

    def open(self, level: str, seed: Any = None) -> dict:
        seed = secrets.token_hex(16) if seed is None else seed
        episode = secrets.token_urlsafe(16)
        self._shifts[episode] = (World(level, seed), threading.Lock())
        return {"id": episode, "url": f"{self.url}/episodes/{episode}", "commitment": commitment(level, seed)}

    def close(self, episode: str, agent_error: str | None = None) -> dict:
        world, lock = self._shifts[episode]
        with lock:
            world.done = True
            return close(world, agent_error)
