import json

from stillgood.cli import GOOD, main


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


def test_verify_expands_a_pattern_the_shell_left_alone(tmp_path, capsys):
    assert main(["judge", GOOD, "--levels", "easy", "--shifts", "2", "--save", str(tmp_path)]) == 0
    assert main(["verify", str(tmp_path / "*.json")]) == 0  # PowerShell and cmd pass the star on
    assert capsys.readouterr().out.count("same result") == 2
    assert main(["verify", str(tmp_path / "nothing*.json")]) == 1  # nothing checked is not a success
