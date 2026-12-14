"""Scripted agents for graph tests: fixed outputs, no domain logic, every call recorded."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.ports import AgentFn

Call = tuple[AgentName, Mapping[str, str]]
"""(agent, inputs_ref) of one call."""

NON_ORCHESTRATOR = tuple(a for a in AgentName if a is not AgentName.ORCHESTRATOR)


def scripted(
    agent: AgentName,
    calls: list[Call],
    *,
    status: AgentStatus = AgentStatus.OK,
    messages: Callable[[int], tuple[AgentMessage, ...]] | None = None,
    act: Callable[[AgentContext, AgentInput, int], None] | None = None,
) -> AgentFn:
    """An agent that records its call and returns ``status`` with ``messages(n)`` where ``n`` is
    how many times this agent has run so far (1 on the first call). ``act(ctx, inp, n)`` runs
    first, for a scripted agent that must also write to the store."""
    count = 0

    def _run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        nonlocal count
        count += 1
        calls.append((agent, dict(inp.inputs_ref)))
        if act is not None:
            act(ctx, inp, count)
        return AgentOutput(
            case_id=inp.case_id,
            run_id=inp.run_id,
            agent=agent,
            status=status,
            messages=messages(count) if messages is not None else (),
            duration_ms=0,
        )

    return _run


def all_ok(calls: list[Call]) -> dict[AgentName, AgentFn]:
    return {agent: scripted(agent, calls) for agent in NON_ORCHESTRATOR}
