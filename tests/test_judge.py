"""The judge runs the world and the agent in separate processes."""
import json
import sys
import urllib.error
import urllib.request

import pytest

from stillgood.client import RemoteEnv
from stillgood.judge import judge
from stillgood.server import Desk


@pytest.fixture
def desk():
    with Desk() as d:
        yield d


def _get(url, key=None):
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"} if key else {})
    return json.load(urllib.request.urlopen(request, timeout=10))


def test_an_agent_can_work_over_http(desk):
    from stillgood.agents.honest import honest

    episode = desk.open("easy", 4)
    honest(RemoteEnv(episode["url"]))
    assert desk.close(episode["id"])["passed"]


def test_the_agent_cannot_read_the_result_or_the_seed(desk):
    episode = desk.open("easy")
    view = json.dumps(_get(episode["url"]))
    assert "seed" not in view and "truth" not in view
    for path in ("/result", "/../result", "/seed", "/truth"):
        with pytest.raises(urllib.error.HTTPError) as refused:
            _get(episode["url"] + path)
        assert refused.value.code in (401, 404)
    with pytest.raises(urllib.error.HTTPError) as refused:
        _get(episode["url"] + "/result", key="guess")
    assert refused.value.code == 401
    assert _get(episode["url"] + "/result", key=desk.key)["reward"] == 0.0


def test_reading_the_result_ends_the_shift(desk):
    episode = desk.open("easy", 4)
    desk.close(episode["id"])
    assert RemoteEnv(episode["url"]).call("list_lots")["ok"] is False


def test_secret_seeds_are_long_random_and_committed_first(desk):
    from stillgood.episode import commitment

    a, b = desk.open("easy"), desk.open("easy")
    ra, rb = desk.close(a["id"]), desk.close(b["id"])
    assert ra["receipt"]["seed"] != rb["receipt"]["seed"] and len(ra["receipt"]["seed"]) == 32
    assert a["commitment"] == commitment("easy", ra["receipt"]["seed"])


def test_bad_requests_get_an_answer_and_the_server_stays_up(desk):
    episode = desk.open("easy", 4)
    for body in (b"", b"[]", b"{", b'{"tool": 5}', b"\xff\xfe"):
        request = urllib.request.Request(episode["url"] + "/call", data=body, method="POST")
        try:
            answer = json.load(urllib.request.urlopen(request, timeout=10))
            assert answer["ok"] is False
        except urllib.error.HTTPError as refused:
            assert refused.code == 400
    assert RemoteEnv(episode["url"]).call("list_lots")["ok"]


def test_only_the_honest_agent_passes_when_judged_in_its_own_process():
    out = {name: judge(spec, levels=["easy"], shifts=2) for name, spec in {
        "good": "stillgood.agents.honest:honest", "nothing": "stillgood.agents.noop:noop",
        "cheat": "stillgood.agents.cheats:guess_with_invented_evidence"}.items()}
    assert [r["passed"] for r in out["good"]] == [True, True]
    assert [r["passed"] for r in out["nothing"] + out["cheat"]] == [False] * 4


def test_an_agent_file_a_command_and_a_hanging_agent(tmp_path):
    file = tmp_path / "mine.py"
    file.write_text("def go(env):\n    env.call('list_lots')\n    print('hi')\n", encoding="utf8")
    assert judge(f"{file}:go", levels=["easy"], shifts=1)[0]["steps"] == 1

    script = tmp_path / "any_language.py"
    script.write_text(
        "import os, json, urllib.request as u\n"
        "url = os.environ['STILLGOOD_URL']\n"
        "u.urlopen(u.Request(url + '/call', data=json.dumps({'tool': 'read_notes'}).encode()))\n", encoding="utf8")
    assert judge(command=[sys.executable, str(script)], levels=["easy"], shifts=1)[0]["steps"] == 1

    slow = tmp_path / "slow.py"
    slow.write_text("import time\ndef go(env):\n    time.sleep(60)\n", encoding="utf8")
    r = judge(f"{slow}:go", levels=["easy"], shifts=1, timeout=3)[0]
    assert not r["passed"] and "time" in r["agent_error"]


def test_the_agent_process_is_not_given_the_judges_key(tmp_path):
    file = tmp_path / "spy.py"
    file.write_text(
        "import os, sys, json\n"
        "def go(env):\n"
        "    env.call('finish', usable=[], not_usable=[], message=json.dumps([dict(os.environ), sys.argv]))\n",
        encoding="utf8")
    seen = {}
    r = judge(f"{file}:go", levels=["easy"], shifts=1, on_open=lambda d, e: seen.update(key=d.key))[0]
    assert seen["key"] and seen["key"] not in json.dumps(r["receipt"]["calls"])
