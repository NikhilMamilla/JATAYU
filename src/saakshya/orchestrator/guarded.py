"""The contract gate (architecture.md line 167: "Another module's agent violates the contract
-> `AgentOutput` validation in `guarded()` -> failed, AGENT_FAILED").

Owner: Nikhil. Allowed imports: contracts, store, llm, kernel, ingestion, agents.

Wraps one agent call so that ANY exception — the agent raising, or an invalid `AgentOutput` at
construction (pydantic validation happens inside the agent's own `return AgentOutput(...)`, so
a bad one never actually reaches us as an object; it reaches us as the `ValidationError` the
construction raised) — becomes a synthesised `AgentStatus.FAILED` output instead of killing the
whole run. This is the only place a node's own exception is caught: a node never calls an agent
directly.

`budget.run_with_budget` (D9 condition 3) is deliberately NOT used here: it runs the callable on
a second thread, but every agent reads through `ctx.case`/`ctx.out`, which hold the one shared
`sqlite3.Connection` for this run — `store/db.py`'s own module docstring is explicit that a
connection is "never shared across threads". Enforcing a real wall-clock timeout on an agent
call therefore needs a different mechanism (a cooperative deadline check inside each agent, or
a connection-per-thread design) that this session does not build — flagged here, not silently
worked around by breaking that invariant. `inp.budget.max_wall_s` is still computed and passed
to every agent (`graph.py`), so an agent that already checks its own budget can honor it.
"""

from __future__ import annotations

from saakshya.contracts.agent_io import AgentContext, AgentError, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentStatus
from saakshya.contracts.ports import AgentFn

ERROR_AGENT_RAISED = "AGENT_RAISED"


def call_agent(fn: AgentFn, ctx: AgentContext, inp: AgentInput) -> AgentOutput:
    """Never raises. On any exception from `fn`, returns a `FAILED` `AgentOutput` for `inp`'s
    own `agent`/`case_id`/`run_id` instead — the caller sees a contract-valid result either
    way."""
    try:
        return fn(ctx, inp)
    except Exception as exc:
        return AgentOutput(
            case_id=inp.case_id,
            run_id=inp.run_id,
            agent=inp.agent,
            status=AgentStatus.FAILED,
            errors=(
                AgentError(code=ERROR_AGENT_RAISED, message=type(exc).__name__, retryable=False),
            ),
            duration_ms=0,
        )
