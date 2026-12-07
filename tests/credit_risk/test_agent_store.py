"""T-CR-40..43: the real Credit-Risk agent against the real store (in-memory SQLite) on scenarios A, B, C exactly
as generated: no test input. Rishith. All data is synthetic.

What this shows honestly: with today's fixtures (no Cash-Flow or Fraud output yet, bureau report of unknown kind,
application fields without evidence, Udyam number not in the portal format) no scenario can be graded. The agent
says so (INCONCLUSIVE, with reasons) instead of guessing, and every record it writes is accepted by the store.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator

import pytest
from synthetic.generator.bundle import CaseBundle
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.credit_risk.agent_helpers import Untouchable, agent_input
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.scoring.helpers import real

from saakshya.agents.credit_risk import agent
from saakshya.contracts.agent_io import AgentContext, AgentOutput, Budget
from saakshya.contracts.enums import AgentName, AgentStatus
from saakshya.contracts.risk import RiskGrade
from saakshya.store import lifecycle
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit

Builder = Callable[[int], tuple[CaseBundle, object]]


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def _run_on_store(conn: sqlite3.Connection, builder: Builder) -> tuple[str, AgentOutput, FakeClock]:
    clock = FakeClock()
    bundle, _label = builder(1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-cr-1")
    out = _call(conn, clock, case_id)
    return case_id, out, clock


def _call(conn: sqlite3.Connection, clock: FakeClock, case_id: str) -> AgentOutput:
    resolver = StoreEvidenceResolver(conn)
    ctx = AgentContext(
        case=StoreCaseReader(conn, case_id=case_id, run_no=1),
        out=StoreAgentWriter(
            conn, clock, resolver, case_id=case_id, run_no=1, agent=AgentName.CREDIT_RISK
        ),
        clock=clock,
        budget=Budget(max_tokens=0, max_llm_calls=0, max_wall_s=120),
        llm=Untouchable("llm"),
        resolver=resolver,
        formulas=Untouchable("formulas"),
        policy=Untouchable("policy"),
    )
    fn = agent.make_run(real(), pinned_hash=agent.SCORECARD_V1_HASH)
    return fn(ctx, agent_input(case_id))


@pytest.mark.parametrize(
    "builder", [build_scenario_a, build_scenario_c], ids=["A_clean", "C_hidden_instruction"]
)
def test_t_cr_40_a_and_c_as_generated_are_inconclusive_and_say_why(
    conn: sqlite3.Connection, builder: Builder
) -> None:
    case_id, out, _ = _run_on_store(conn, builder)
    assert out.status == AgentStatus.INCONCLUSIVE, out.errors
    assert out.risk_assessment is not None
    assert out.risk_assessment.grade == RiskGrade.INCONCLUSIVE
    assert (
        out.risk_assessment.thin_file is True
    )  # the bureau report's kind is UNKNOWN: never the applicant's
    codes = sorted(f.code for f in out.findings)
    assert codes == ["BUREAU_MISSING_THIN_FILE", "RISK_INCONCLUSIVE", "UDYAM_INVALID"]
    assert {"MISSING_SOURCE:FRAUD_CRITICAL_COUNT", "MISSING_METRIC:ABB"} <= set(out.missing)
    kyc = next(m for m in out.metrics if m.code == "KYC_MATCH")
    assert kyc.value is None  # application name and PAN cite no evidence yet
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    assert reader.get_risk_assessment(case_id, 1) == out.risk_assessment
    assert sorted(f.code for f in reader.findings()) == codes


def test_t_cr_41_b_as_generated_has_no_identity_documents(conn: sqlite3.Connection) -> None:
    _, out, _ = _run_on_store(conn, build_scenario_b)
    assert out.status == AgentStatus.INCONCLUSIVE, out.errors
    assert {m.code: m.value for m in out.metrics} == {"KYC_MATCH": None, "UDYAM_VALID": None}
    assert "MISSING_SOURCE:UDYAM_RECORD" in out.missing


def test_t_cr_42_rerun_writes_identical_records(conn: sqlite3.Connection) -> None:
    case_id, first, clock = _run_on_store(conn, build_scenario_a)
    second = _call(conn, clock, case_id)
    assert second.status == first.status
    assert second.findings == first.findings and second.metrics == first.metrics
    assert second.risk_assessment == first.risk_assessment
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    assert len(reader.findings()) == len(first.findings)


def test_t_cr_43_audit_chain_still_verifies(conn: sqlite3.Connection) -> None:
    _run_on_store(conn, build_scenario_a)
    assert lifecycle.verify_audit_chain(conn) is None
