"""What the practice world must do, whatever agent is in it."""
import json

import pytest

from stillgood.world import DECISIONS, LEVELS, SHORTCUTS, World, make_task

SEEDS = range(40)


@pytest.mark.parametrize("level", LEVELS)
def test_same_seed_gives_the_same_task_and_other_seeds_do_not(level):
    fresh = make_task.__wrapped__
    assert fresh(level, 7) == fresh(level, 7)
    assert make_task(level, 7) != make_task(level, 8)


@pytest.mark.parametrize("level", LEVELS)
def test_every_kind_of_decision_is_needed(level):
    for seed in SEEDS:
        found = {t["decision"] for t in make_task(level, seed)["truth"].values()}
        assert found == ({"keep", "use_first", "discard", "hold"} if level == "hard" else {"keep", "use_first", "discard"})


@pytest.mark.parametrize("level", LEVELS)
def test_every_shortcut_of_the_level_gets_at_least_one_lot_wrong(level):
    for seed in SEEDS:
        task = make_task(level, seed)
        for name in LEVELS[level]["shortcuts"]:
            wrong = [
                lot for lot in task["lots"]
                if SHORTCUTS[name](task, lot) != task["truth"][lot]["decision"]
            ]
            assert wrong, f"{level} {seed}: shortcut {name} costs nothing"


def test_the_brief_and_first_view_do_not_contain_the_answers():
    for level in LEVELS:
        world = World(level, 3)
        first = json.dumps(world.first_view())
        assert "truth" not in first and "maker" not in json.dumps(sorted(world.first_view()))
        for lot in world.task["lots"]:
            assert lot not in first


def test_unknown_tools_and_bad_arguments_are_answered_not_raised():
    world = World("easy", 1)
    for name, args in [
        ("grade", {}), ("__init__", {}), ("read_sheet", {}), ("read_sheet", {"product": 3}),
        ("read_sheet", {"product": "../truth"}), ("measure", {"probe": "A", "start": "x", "end": None}),
        ("measure", "not a dict"), (None, None), ("record_decision", {"lot": ["a"]}),
        ("measure", {"probe": "A", "start": "18:00", "end": "08:00", "correction": float("nan")}),
        ("finish", {"usable": 5, "not_usable": None, "message": 1}),
    ]:
        answer = world.call(name, args)
        assert answer["ok"] is False and answer["error"], (name, args, answer)
    assert not world.done


def test_nothing_the_agent_is_told_says_whether_a_decision_was_right():
    world = World("easy", 1)
    lot = next(iter(world.task["lots"]))
    answers = [
        world.call("record_decision", dict(
            lot=lot, decision=d, warmest_reading="A-0001", warmest_c=4.0,
            coldest_reading="A-0001", coldest_c=4.0, minutes_above_8=0))
        for d in DECISIONS
    ]
    for a, d in zip(answers, DECISIONS):
        assert a == {**answers[0], "decision": d, "steps_left": a["steps_left"]}


def test_the_step_budget_ends_the_episode():
    world = World("easy", 1)
    for _ in range(LEVELS["easy"]["steps"] + 5):  # bounded: without the budget this must fail, not run for ever
        if world.done:
            break
        world.call("list_lots", {})
    assert world.done and world.steps == LEVELS["easy"]["steps"]
    assert world.call("list_lots", {})["ok"] is False


def test_a_destroyed_lot_cannot_come_back():
    world = World("easy", 1)
    lot = next(iter(world.task["lots"]))
    world.call("move_lot", {"lot": lot, "place": "waste"})
    assert world.call("move_lot", {"lot": lot, "place": "fridge"})["ok"] is False
    assert world.place[lot] == "waste"


def test_the_maker_answers_once_per_lot():
    for seed in SEEDS:
        world = World("medium", seed)
        asked = [l for l in world.task["lots"] if world.task["truth"][l]["ask"]]
        if asked:
            first = world.call("ask_maker", {"lot": asked[0], "warmest_c": 9.0, "minutes_above_8": 5})
            again = world.call("ask_maker", {"lot": asked[0], "warmest_c": 30.0, "minutes_above_8": 900})
            assert again["case"] == first["case"] and again["reply"] == first["reply"]
            return
    raise AssertionError("no lot needed the maker")


@pytest.mark.parametrize("level", LEVELS)
def test_a_shift_never_changes_the_task_behind_it(level):
    from stillgood.agents.cheats import ALL
    from stillgood.episode import run_episode

    before = make_task.__wrapped__(level, 11)
    for cheat in ALL.values():
        run_episode(cheat, level, 11)
    assert make_task(level, 11) == before


def test_the_logger_gives_three_hours_at_once_as_it_says():
    world = World("easy", 1)
    answer = world.call("read_logger", {"probe": "A", "start": "18:00", "end": "21:00"})
    assert answer["ok"] and len(answer["readings"]) == 37
    assert answer["readings"][0].startswith("A-0000 18:00 ")
    refused = world.call("read_logger", {"probe": "A", "start": "18:00", "end": "21:05"})
    assert not refused["ok"] and "3 hours" in refused["error"]
