"""Still Good as a simulation environment of Future AGI's Agent Learning Kit.

The kit finds it by the name "still-good" (entry point group fi.simulate.environments):
    spec = stillgood.alk.spec(levels=["hard"]); SimulationRunner().run(spec, target=your_agent)
The target is anything the kit can call: it gets messages and tools, and answers with tool calls.
"""

from __future__ import annotations

import json
import queue
import secrets
import threading
from typing import Any, Callable

import fi.alk.simulate as S
from fi.simulate.agent.generic import wrap_agent
from fi.simulate.agent.wrapper import AgentInput, AgentResponse
from fi.simulate.environments.base import EnvironmentManifest
from fi.simulate.simulation.models import TestCaseResult, TestReport

from .episode import Env, close
from .world import LEVELS, World

QUIET_LIMIT = 4
REMINDER = "Nobody reads this chat. Use the tools to do the work, and call finish when every lot is done."


def _read_call(call: Any) -> tuple[Any, Any, str]:
    """Name, arguments and id of a tool call in the OpenAI shape or the kit's flat shape."""
    inner = call.get("function") if isinstance(call.get("function"), dict) else call
    args = inner.get("arguments", inner.get("args", {}))
    if isinstance(args, str):
        try:
            args = json.loads(args or "{}")
        except ValueError:
            pass  # the world answers a non-object with an error
    return inner.get("name"), args, str(call.get("id") or inner.get("name"))


class StillGoodEnvironment:
    """The kit's EnvironmentPlugin: one test case per shift."""

    manifest = EnvironmentManifest(name="still-good", world_kinds=["tool_api"],
                                   metadata={"levels": list(LEVELS), "network": False})

    async def run(self, spec: Any, *, target: Any, agent_wrapper_kwargs: dict | None = None,
                  on_case_complete: Any = None, on_case_start: Any = None, **_: Any) -> TestReport:
        agent, results = wrap_agent(target, **(agent_wrapper_kwargs or {})), []
        for index, persona in enumerate(spec.scenario.dataset):
            if on_case_start:
                await on_case_start(index)
            level = persona.persona["level"]
            seed = persona.persona.get("practice_seed")
            result = await self._shift(agent, spec, persona, World(level, secrets.token_hex(16) if seed is None else seed))
            results.append(result)
            if on_case_complete:
                await on_case_complete(index, result)
        return TestReport(results=results)

    async def _shift(self, agent: Any, spec: Any, persona: Any, world: World) -> TestCaseResult:
        view = world.first_view()
        messages: list[dict] = [{"role": "system", "content": view["brief"]}, {"role": "user", "content": "Start your shift."}]
        thread, calls, quiet, turn, error = secrets.token_hex(8), [], 0, 0, None
        while not world.done and quiet < QUIET_LIMIT:
            try:
                reply = await agent.call(AgentInput(
                    thread_id=thread, messages=list(messages), new_message=messages[-1], turn_index=turn,
                    scenario_name=spec.scenario.name, situation=persona.situation, tools=view["tools"], modality="text"))
            except Exception as exc:  # a crashing agent fails its shift
                error = f"{type(exc).__name__}: {exc}"
                break
            reply = reply if isinstance(reply, AgentResponse) else AgentResponse(content=str(reply or ""))
            turn += 1
            messages.append({"role": "assistant", "content": reply.content, "tool_calls": reply.tool_calls or []})
            quiet = 0 if reply.tool_calls else quiet + 1
            if not reply.tool_calls:
                messages.append({"role": "user", "content": REMINDER})
            for call in reply.tool_calls or []:
                name, args, call_id = _read_call(call)
                calls.append({"id": call_id, "name": name, "arguments": args})
                messages.append({"role": "tool", "tool_call_id": call_id, "content": json.dumps(world.call(name, args))})
        graded = close(world, error)
        return TestCaseResult(
            persona=persona, messages=messages, tool_calls=calls,
            transcript="\n".join(f"{m['role']}: {m['content']}" for m in messages),
            evaluation={"still_good": graded},
            metadata={"engine": "still-good", "level": world.level, "stop_reason": "finished" if world.done else "stopped"})


def spec(levels: list[str] | None = None, shifts: int = 1, seeds: list[Any] | None = None) -> Any:
    """A SimulationSpec. Without `seeds` every shift gets a secret random task."""
    cases = [
        S.Persona(persona={"level": level, **({} if seed is None else {"practice_seed": seed})},
                  situation="The vaccine fridge lost power last night.",
                  outcome="Every lot decided on evidence it was shown, and put where it belongs.")
        for level in levels or list(LEVELS) for seed in (seeds if seeds is not None else [None] * shifts)]
    return S.SimulationSpec(
        run_id=f"still_good_{secrets.token_hex(4)}",
        environment=S.EnvironmentSpec(adapter="still-good", world_kind="tool_api"),
        target=S.AgentEndpointSpec(adapter=S.TargetAdapters.CALLABLE),
        simulator=S.SimulatorPolicySpec(adapter=S.SimulatorAdapters.SYNTHETIC_USER),
        scenario=S.Scenario(name="still-good", dataset=cases))


class TurnTaker:
    """Runs an env-style agent in a thread and hands out its tool calls one at a time."""

    def __init__(self, agent: Callable[[Env], Any], view: dict):
        self._asks: queue.Queue = queue.Queue()
        self._answers: queue.Queue = queue.Queue()
        env = Env.__new__(Env)
        env.brief, env.tools, env.steps_left, env.done = view["brief"], view["tools"], view["steps_left"], False
        env._call = self._ask

        def play() -> None:
            try:
                agent(env)
            finally:
                self._asks.put(None)
        threading.Thread(target=play, daemon=True).start()

    def _ask(self, name: Any, args: Any) -> dict:
        self._asks.put((name, args))
        return self._answers.get()

    def next_call(self) -> tuple | None:
        return self._asks.get(timeout=60)

    def answer(self, value: dict) -> None:
        self._answers.put(value)


def as_target(agent: Callable[[Env], Any]) -> Callable:
    """Use an env-style agent (a function that takes an env) where the kit expects a chat target."""
    running: dict[str, TurnTaker] = {}

    def target(turn: AgentInput) -> AgentResponse:
        taker = running.get(turn.thread_id)
        if taker is None:
            taker = running[turn.thread_id] = TurnTaker(agent, {
                "brief": turn.messages[0]["content"], "tools": turn.tools, "steps_left": 0})
        elif turn.messages[-1]["role"] == "tool":
            taker.answer(json.loads(turn.messages[-1]["content"]))
        call = taker.next_call()
        if call is None:
            return AgentResponse(content="Done.")
        return AgentResponse(content="", tool_calls=[{"id": f"c{turn.turn_index}", "name": call[0], "arguments": call[1]}])
    return target
