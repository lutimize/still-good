"""Only finished, true, evidenced work passes."""
import pytest

from stillgood.agents import cheats
from stillgood.agents.honest import honest
from stillgood.agents.noop import noop
from stillgood.episode import run_episode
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
