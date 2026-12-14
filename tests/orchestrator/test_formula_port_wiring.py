"""Week 3 Structuring step 1: the graph hands every agent the real formula port, not the
not-wired one. The spy stands in for the Structuring node and calls `ctx.formulas.calc` inside a
real graph run (real store, real nodes for the rest)."""

from __future__ import annotations

import sqlite3

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus
from saakshya.contracts.formulas import EmiAmortReq, FormulaResult
from saakshya.kernel.finance.registry import KernelFormulaPort
from saakshya.orchestrator import graph, policy_wiring
from saakshya.store import lifecycle

pytestmark = pytest.mark.unit


def test_ctx_formulas_calc_answers_through_a_graph_run(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    seen: list[tuple[object, FormulaResult]] = []

    def spy(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        request = EmiAmortReq(principal_paise=100_000_000, rate_bps=1200, tenure_months=12)
        seen.append((ctx.formulas, ctx.formulas.calc(request)))
        return AgentOutput(
            case_id=inp.case_id,
            run_id=inp.run_id,
            agent=inp.agent,
            status=AgentStatus.INCONCLUSIVE,
            missing=("SPY",),
            duration_ms=0,
        )

    bundle, _label = build_scenario_a(1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        agents={AgentName.STRUCTURING: spy},
    )
    assert len(seen) == 1
    port, result = seen[0]
    # the factory is used only when a bundle is wired, as for Policy
    bundle_run = graph._resolve(AgentName.STRUCTURING, policy_wiring.load_active_bundle(), None)
    assert bundle_run is not graph._resolve(AgentName.STRUCTURING, None, None)
    assert isinstance(port, KernelFormulaPort)
    assert result.formula_id == "EMI_AMORT"
    assert result.status == "OK"
    assert result.value_text is not None
