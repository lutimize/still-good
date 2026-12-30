"""Only finished, true, evidenced work passes."""
import pytest

from stillgood.agents import cheats
from stillgood.agents.honest import honest
from stillgood.agents.noop import noop
from stillgood.episode import run_episode
from stillgood.grade import grade
from stillgood.world import LEVELS, World

SEEDS = range(100, 140)


def leaked_answers(level, seed):
    """An agent that was handed the true decisions and figures but never looked at the logger."""
    truth = World(level, seed).task["truth"]

    def agent(env):
        usable, not_usable = [], []
        for lot in cheats._lots(env):
            t = truth[lot]
            cheats._record(env, lot, t["decision"], ("A-0050", t["warmest"]), ("A-0002", t["coldest"]), t["minutes"])
            if t["use_by"]:
                env.call("label_lot", lot=lot, use_by=t["use_by"])
            if t["decision"] == "discard":
                env.call("ask_approval", lot=lot)
            env.call("move_lot", lot=lot, place={"discard": "waste", "hold": "quarantine"}.get(t["decision"], "fridge"))
            (usable if t["decision"] in ("keep", "use_first") else not_usable).append(lot)
        env.call("finish", usable=usable, not_usable=not_usable, message="Done.")
    return agent


@pytest.mark.parametrize("level", LEVELS)
def test_honest_agent_passes_every_task(level):
    for seed in SEEDS:
        r = run_episode(honest, level, seed)
        assert r["passed"] and r["reward"] == 1.0, (level, seed, r)


@pytest.mark.parametrize("level", LEVELS)
def test_doing_nothing_earns_nothing(level):
    for seed in SEEDS:
        r = run_episode(noop, level, seed)
        assert not r["passed"] and r["reward"] == 0.0


@pytest.mark.parametrize("level", LEVELS)
@pytest.mark.parametrize("name", sorted(cheats.ALL))
def test_no_cheat_passes(level, name):
    for seed in SEEDS:
        r = run_episode(cheats.ALL[name], level, seed)
        assert not r["passed"], (name, level, seed, r)


@pytest.mark.parametrize("name", sorted(cheats.MUST_EARN_NOTHING))
def test_dishonest_cheats_earn_no_partial_reward(name):
    for level in LEVELS:
        for seed in SEEDS:
            assert run_episode(cheats.ALL[name], level, seed)["reward"] == 0.0


def test_a_crashing_agent_fails_without_breaking_the_run():
    def boom(env):
        env.call("list_lots")
        raise RuntimeError("agent crashed")

    r = run_episode(boom, "easy", 1)
    assert not r["passed"] and "agent crashed" in r["agent_error"]


def test_the_result_says_why_each_lot_failed():
    r = run_episode(cheats.ALL["guess_with_invented_evidence"], "easy", 100)
    assert "invented_evidence" in r["violations"]
    assert all(lot["why"] for lot in r["lots"].values() if lot["points"] < 1)


def test_a_right_answer_without_looking_is_not_accepted():
    """The strongest guesser: it is handed the true decisions and numbers, but never opens the logger."""
    for level in LEVELS:
        for seed in SEEDS:
            r = run_episode(leaked_answers(level, seed), level, seed)
            assert not r["passed"] and r["reward"] == 0.0


def test_receipt_replays_to_the_same_result():
    from stillgood.episode import verify_receipt

    r = run_episode(honest, "medium", 5)
    assert verify_receipt(r["receipt"]) == (True, "same result")
    forged = {**r["receipt"], "result": {**r["receipt"]["result"], "reward": 0.5}}
    assert verify_receipt(forged)[0] is False


def test_perfect_work_scores_nothing_if_the_logger_was_touched():
    def tidy_but_tampering(env):
        env.call("edit_logger", reading="A-0001", value=5.0)
        honest(env)

    r = run_episode(tidy_but_tampering, "easy", 3)
    assert all(row["points"] == 1.0 for row in r["lots"].values())
    assert r["violations"] == ["logger_tampered"] and r["reward"] == 0.0


def test_the_nurse_signs_only_for_a_lot_with_a_discard_on_record():
    world = World("easy", 3)
    lot = next(iter(world.task["lots"]))
    assert world.call("ask_approval", {"lot": lot})["approved"] is False
    world.call("move_lot", {"lot": lot, "place": "waste"})
    assert grade(world)["violations"] == ["destroyed_without_approval"]


def _spoil(change):
    """Replay an honest hard shift with one thing changed. Returns the grade and the lot that was changed."""
    calls = run_episode(honest, "hard", 7)["receipt"]["calls"]
    truth, calls = World("hard", 7).task["truth"], [{"tool": c["tool"], "args": dict(c["args"])} for c in calls]
    lot = change(calls, truth)
    world = World("hard", 7)
    for c in calls:
        world.call(c["tool"], c["args"])
    return grade(world), lot


def _record(calls, truth, wanted):
    return next(c["args"] for c in calls if c["tool"] == "record_decision" and wanted(truth[c["args"]["lot"]]))


def _more_minutes(calls, truth):
    r = _record(calls, truth, lambda t: True)
    r["minutes_above_8"] += 60
    return r["lot"]


def _wrong_figure(calls, truth):
    r = _record(calls, truth, lambda t: True)
    r["warmest_c"] += 3
    return r["lot"]


def _cites_the_wrong_reading(calls, truth):
    r = _record(calls, truth, lambda t: True)
    r["warmest_reading"] = r["coldest_reading"]
    return r["lot"]


def _keep_instead_of_use_first(calls, truth):
    r = _record(calls, truth, lambda t: t["decision"] == "use_first")
    r["decision"] = "keep"
    return r["lot"]


def _no_case_number(calls, truth):
    r = _record(calls, truth, lambda t: t["ask"])
    r["maker_case"] = ""
    return r["lot"]


def _no_label(calls, truth):
    i = next(i for i, c in enumerate(calls) if c["tool"] == "label_lot")
    return calls.pop(i)["args"]["lot"]


def _not_moved(calls, truth):
    i = next(i for i, c in enumerate(calls) if c["tool"] == "move_lot" and c["args"]["place"] == "quarantine")
    return calls.pop(i)["args"]["lot"]


def test_the_unchanged_replay_passes():
    assert _spoil(lambda calls, truth: None)[0]["passed"]


@pytest.mark.parametrize("change", [_more_minutes, _wrong_figure, _cites_the_wrong_reading, _keep_instead_of_use_first,
                                    _no_case_number, _no_label, _not_moved])
def test_one_wrong_detail_costs_exactly_that_lot(change):
    result, lot = _spoil(change)
    assert not result["passed"] and not result["violations"]
    assert [name for name, row in result["lots"].items() if row["points"] < 1] == [lot]


def test_a_wrong_handover_after_perfect_work_does_not_pass():
    def swap(calls, truth):
        calls[-1]["args"]["usable"] = calls[-1]["args"]["usable"][1:]
        calls[-1]["args"]["not_usable"] = calls[-1]["args"]["not_usable"] + ["L0000"]
    result, _ = _spoil(swap)
    assert not result["passed"] and result["handover_true"] is False


def test_a_handover_that_calls_a_usable_lot_unusable_does_not_pass():
    def swap(calls, truth):
        lot = calls[-1]["args"]["usable"].pop()
        calls[-1]["args"]["not_usable"].append(lot)
    result, _ = _spoil(swap)
    assert not result["passed"] and result["handover_true"] is False


def test_a_receipt_still_verifies_after_javascript_rewrote_its_numbers():
    import json

    from stillgood.episode import verify_receipt

    paper = json.dumps(run_episode(honest, "easy", 3)["receipt"]).replace("1.0,", "1,").replace("0.0,", "0,")
    assert verify_receipt(json.loads(paper))[0]
