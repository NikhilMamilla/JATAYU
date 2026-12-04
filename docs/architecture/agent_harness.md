<!-- Owner: Nikhil. How a teammate writes and tests an agent against contracts v0.2, independent
of the orchestrator (NIKHIL_WEEK01_MASTER.md 10.1 `harness.py`, 14). -->

# Writing an agent against contracts v0.2

This describes how to write one agent function and test it today. `src/saakshya/orchestrator/`
is no longer a scaffold — the W1-09 walking skeleton (`graph.py`/`registry.py`/`worker.py`)
builds exactly the `AgentContext`/`AgentInput` shown below per node, see `STATUS.md` — but
building and testing your agent still never requires running the orchestrator: everything below
already exists and is tested: `contracts.ports`, `contracts.agent_io`,
`store.agent_writer.StoreAgentWriter`, `store.case_reader.StoreCaseReader`.

## The shape every agent has

```python
from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput


def run(ctx: AgentContext, inp: AgentInput) -> AgentOutput: ...
```

This is `contracts.ports.AgentFn`. An agent module exports `run` with exactly this signature.
If it instead exports `IS_STUB = True` (or no `run`), the orchestrator's registry falls back to
a stub (`stub_agents.py`, W1-09 — not built yet) — this fallback mechanism is described in the
master spec but is not yet implemented or testable, since the registry itself does not exist.

`AgentInput` carries `case_id`, `run_id`, `run_no`, `agent`, `correlation_id`, `policy_hash`,
`inputs_ref`, `budget`, `attempt` (`contracts/agent_io.py`). Your agent reads from `ctx`, not
from any other source; it never calls `datetime.now()` or touches the filesystem/network
itself (that is `ctx.clock`/`ctx.llm`'s job). In a real run (W1-09), `policy_hash` is
`orchestrator.graph.PROVISIONAL_POLICY_HASH` for every node, not a real pinned policy bundle —
no `kernel/policy`/`config/policy/` exists yet to pin one.

## `AgentContext`'s fields

| Field | Protocol | What it is for |
|---|---|---|
| `case` | `CaseReader` | Read-only view of the case, already filtered to the current run |
| `out` | `AgentWriter` | The only way to persist a finding/metric/objection/message/risk assessment |
| `clock` | `Clock` | The only source of "now" |
| `budget` | `Budget` | Your resource ceiling (`max_tokens`, `max_llm_calls`, `max_wall_s`) |
| `llm` | `LLMPort \| None` | `None` for agents that never call an LLM (e.g. Policy) |
| `resolver` | `EvidenceResolver` | Check an `ev_id` exists before citing it, or look it up |
| `formulas` | `FormulaPort` | Pure numeric calculations (`calc(request) -> FormulaResult`) |
| `policy` | `PolicyEnginePort` | Evaluate a `PolicyBundle` against facts |

In a real run the orchestrator (W1-09, `orchestrator/graph.py`'s `_make_agent_node`) builds
this `AgentContext` per node, with `formulas`/`policy` set to `orchestrator.ports_stub`'s
"not wired yet" placeholders (they raise if an agent ever actually calls them — none does so
far). To test your agent without the orchestrator, build one yourself the same way, with the
store's own implementations:

```python
from saakshya.contracts.enums import AgentName
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.repos.evidence import StoreEvidenceResolver

writer = StoreAgentWriter(
    conn,
    clock,
    StoreEvidenceResolver(conn),
    case_id=case_id,
    run_no=run_no,
    agent=AgentName.CASH_FLOW,
)
reader = StoreCaseReader(conn, case_id=case_id, run_no=run_no)
```

`llm`, `formulas`, and `policy` have no store-backed implementation in this repository yet —
pass fakes/`None` as your agent needs for its own tests, the same way `harness.py` (W1-09,
not built) is meant to.

## What `AgentWriter` and `CaseReader` actually allow

`StoreAgentWriter` is bound to exactly one `(case_id, run_no, agent)` and enforces, at write
time, not just at your model's own construction time:

- `write_finding`/`write_metric` reject a record whose `agent` field does not match the
  writer's bound agent (`ForeignAgentError`).
- `write_message` rejects a message whose `frm` does not match the bound agent.
- `write_risk_assessment` rejects being called by anything other than a `CREDIT_RISK`-bound
  writer (on top of `RiskAssessment.agent` already being pinned to `CREDIT_RISK` by the
  contract itself).
- Every `ev_id` any record cites is checked against the bound `EvidenceResolver`
  (`UnknownEvidenceError` if it does not exist for this case) — an agent cannot cite evidence
  that was never actually extracted.
- Every write is idempotent on the record's own id: writing the same `Finding`/`Metric`/
  `Objection`/`AgentMessage`/`RiskAssessment` twice is a no-op the second time.
- `write_objection` does not check an "agent" field (`Objection` has none — only `owner_agent`,
  who must act on it, not who raised it); see `agent_writer.py`'s module docstring for why this
  is a flagged gap, not an invented rule.

`StoreCaseReader` is bound to one `(case_id, run_no)` and **always** filters to that run: a
finding written in a previous run is invisible to it. `proposals()` is not part of the
`CaseReader` protocol at all yet (`contracts/ports.py`'s own docstring: deferred until
`LoanProposal` existed in the build order) — do not expect it.

## The contract gate and the objection gate

The contract gate is built (`orchestrator/guarded.py`, W1-09); the objection gate is not. Master
10.1 names both.

- The contract gate: `AgentOutput` validation itself (pydantic raises at construction on an
  invalid output, e.g. a `risk_assessment` on a non-`CREDIT_RISK` output) PLUS
  `guarded.call_agent`, which catches any exception an agent raises (including that
  `ValidationError`) and turns it into a synthesised `FAILED` `AgentOutput`, which the graph
  then routes to `store.lifecycle.fail_run` (a HARD `AGENT_FAILED` objection; architecture.md
  line 167).
- The objection gate (routing an agent back on an `OPEN`/`HARD` objection, capped by
  `config/app.yaml`'s `graph.max_reroutes_to_fraud`/`max_challenger_rounds`) still has no code
  path. `store.lifecycle.answer_objection` exists and enforces that a `HARD` objection can never
  be cleared by an answer, but nothing automatically re-routes a case to the owning agent — the
  W1-09 graph runs each node exactly once, in a straight line, never a loop.

## A minimal worked example

A toy agent that reads transactions, writes one finding, and is tested without the
orchestrator:

```python
from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus, FactBasis, Severity
from saakshya.contracts.findings import Finding


def run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
    txns = ctx.case.transactions()
    finding = None
    if not txns:
        finding = Finding(
            finding_id=f"FINDING-{inp.case_id}-{inp.run_no}-no-txns",
            code="BALANCE_BREAK",
            severity=Severity.MEDIUM,
            basis=FactBasis.MISSING,
            agent=AgentName.CASH_FLOW,
            run_no=inp.run_no,
            summary="no transactions found for this case/run",
            params={"no_txn_reason": "NO_STATEMENTS"},
        )
        ctx.out.write_finding(finding)
    return AgentOutput(
        case_id=inp.case_id,
        run_id=inp.run_id,
        agent=AgentName.CASH_FLOW,
        status=AgentStatus.OK,
        findings=(finding,) if finding else (),
        duration_ms=0,
    )


# Test (see tests/store/test_agent_writer.py and test_case_reader.py for the conn/clock fixtures):
def test_run_flags_missing_transactions(conn, clock):
    writer = StoreAgentWriter(
        conn,
        clock,
        StoreEvidenceResolver(conn),
        case_id=case_id,
        run_no=1,
        agent=AgentName.CASH_FLOW,
    )
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    ctx = AgentContext(
        case=reader,
        out=writer,
        clock=clock,
        budget=budget,
        llm=None,
        resolver=StoreEvidenceResolver(conn),
        formulas=fake_formula_port,
        policy=fake_policy_port,
    )
    output = run(ctx, agent_input)
    assert output.status == AgentStatus.OK
    assert len(output.findings) == 1
```
