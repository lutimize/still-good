"""The model agent, against a scripted chat server (no real model needed)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from stillgood.agents.llm import ModelAgent
from stillgood.episode import run_episode


def _serve(replies):
    seen = []

    class Chat(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            body = json.dumps({"choices": [{"message": replies[min(len(seen) - 1, len(replies) - 1)]}],
                               "usage": {"prompt_tokens": 10, "completion_tokens": 5}}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass
    server = HTTPServer(("127.0.0.1", 0), Chat)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}/v1", seen


def _tool(name, args, id="c1"):
    return {"role": "assistant", "content": None,
            "tool_calls": [{"id": id, "type": "function", "function": {"name": name, "arguments": args}}]}


def test_tool_calls_reach_the_world_and_answers_go_back():
    server, url, seen = _serve([
        _tool("list_lots", "{}"), _tool("read_sheet", "{not json"),
        _tool("finish", json.dumps({"usable": [], "not_usable": []}))])  # sent twice: the first one is held for a review
    r = run_episode(ModelAgent("m", url), "easy", 1)
    server.shutdown()
    assert [c["tool"] for c in r["receipt"]["calls"]] == ["list_lots", "read_sheet", "finish"]
    assert seen[1]["messages"][-1]["role"] == "tool" and '"lots"' in seen[1]["messages"][-1]["content"]
    assert "JSON" in seen[2]["messages"][-1]["content"]


def test_a_model_that_only_talks_is_reminded_then_stopped():
    server, url, seen = _serve([{"role": "assistant", "content": "All lots are safe!"}])
    r = run_episode(ModelAgent("m", url), "easy", 1)
    server.shutdown()
    assert len(seen) == 4 and r["steps"] == 0 and r["reward"] == 0.0


def test_date_sums_are_done_by_the_agents_own_tool_and_cost_no_shift_call():
    """A trace showed the model counting 30 days on from 2027-02-09 in its head and writing 2027-03-10."""
    server, url, seen = _serve([
        _tool("add_days", json.dumps({"date": "2027-02-09", "days": 30})), _tool("add_days", '{"date": "soon"}'),
        _tool("finish", json.dumps({"usable": [], "not_usable": []}))])
    r = run_episode(ModelAgent("m", url), "easy", 1)
    server.shutdown()
    assert "add_days" in [t["function"]["name"] for t in seen[0]["tools"]]
    assert json.loads(seen[1]["messages"][-1]["content"]) == {"ok": True, "date": "2027-03-11"}
    assert json.loads(seen[2]["messages"][-1]["content"])["ok"] is False
    assert [c["tool"] for c in r["receipt"]["calls"]] == ["finish"]


def test_the_first_finish_is_held_for_one_review():
    """A trace showed a lot at -0.8 C released under a sheet that says discard below 0, with 75 calls left unused."""
    server, url, seen = _serve([_tool("finish", json.dumps({"usable": [], "not_usable": []}))])
    r = run_episode(ModelAgent("m", url), "easy", 1)
    server.shutdown()
    held = json.loads(seen[1]["messages"][-1]["content"])
    assert held["ok"] is True and held["handed_over"] is False and "look its numbers up again" in held["last_check"]
    assert len(seen) == 2 and r["finished"] and r["steps"] == 1
