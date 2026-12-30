import json

from stillgood.cli import main


def test_track_test_says_only_the_honest_agent_passes(capsys):
    assert main(["track-test", "--shifts", "1", "--levels", "easy", "--cheat", "just_says_done"]) == 0
    out = capsys.readouterr().out
    assert "ONLY THE GOOD AGENT PASSED" in out


def test_judge_saves_receipts_that_verify(tmp_path, capsys):
    main(["judge", "stillgood.agents.honest:honest", "--levels", "easy", "--shifts", "1", "--save", str(tmp_path)])
    file = next(tmp_path.glob("*.json"))
    assert main(["verify", str(file)]) == 0
    paper = json.loads(file.read_text(encoding="utf8"))
    paper["receipt"]["result"]["reward"] = 0.1
    file.write_text(json.dumps(paper), encoding="utf8")
    assert main(["verify", str(file)]) == 1
