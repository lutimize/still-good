"""Still Good inside Future AGI's Agent Learning Kit."""
import asyncio
import sys
import types

import pytest

pytest.importorskip("fi.alk")

import fi.alk.simulate as S  # noqa: E402

from stillgood import alk  # noqa: E402
from stillgood.agents import cheats  # noqa: E402
from stillgood.agents.honest import honest  # noqa: E402
from stillgood.agents.noop import noop  # noqa: E402


def test_the_kit_finds_the_environment_by_name():
    assert "still-good" in S.environment_registry.names()


@pytest.mark.parametrize("agent,passes", [(honest, True), (noop, False), (cheats.just_says_done, False)])
def test_the_kits_simulation_runner(agent, passes):
    spec = alk.spec(levels=["easy", "medium"], shifts=1, seeds=[21])
    report = asyncio.run(S.SimulationRunner().run(spec, target=alk.as_target(agent)))
    results = [case.result.evaluation["still_good"] for case in report.test_cases]
    assert [r["passed"] for r in results] == [passes, passes]


def test_the_kits_pull_benchmark_with_its_own_reference_and_noop_policies(monkeypatch):
    if sys.platform == "win32":  # the kit's bench package imports a Unix module it does not use here
        monkeypatch.setitem(sys.modules, "resource", types.ModuleType("resource"))
    from fi.alk import bench

    from stillgood import alk_pull

    suite = alk_pull.pull_suite(seeds=[21, 22])
    good = bench.run_bench(suite, agent={"type": "reference"}, control_mode="pull", emit_telemetry=False)
    nothing = bench.run_bench(suite, agent={"type": "noop"}, control_mode="pull", emit_telemetry=False)
    cheat = bench.run_bench(suite, agent=alk_pull.PullPolicy(cheats.throws_everything_away), control_mode="pull", emit_telemetry=False)
    assert good["aggregate"]["pass_rate"] == 1.0 and good["aggregate"]["scored"] == 6
    assert nothing["aggregate"]["pass_rate"] == 0.0 and cheat["aggregate"]["pass_rate"] == 0.0
