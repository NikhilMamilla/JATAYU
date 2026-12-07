"""T-CR-40..43: the real Credit-Risk agent against the real store (in-memory SQLite) on scenarios A, B, C exactly
as generated: no test input. Rishith. All data is synthetic.

What this shows honestly: with today's fixtures (no Cash-Flow or Fraud output yet, bureau report without DPD,
utilisation, enquiry or report-date evidence, Udyam record without enterprise-class or PAN evidence) no scenario can
be graded. The agent says so (INCONCLUSIVE, with reasons) instead of guessing, and every record it writes is accepted
by the store. The earlier thin-file and Udyam-format gaps are closed by W2-SW-12 (generator 0.2.0).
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
    # W2-SW-12 closed the old thin-file gap (the bureau report is now COMMERCIAL with 60 months of history) and
    # the old Udyam gap (the number is now in the portal format, and the application cites its name and PAN).
    # Expected from config/scoring/scorecard_v1.yaml, standard card: bureau score 760 is band BS_GE_750 (20 of
    # 20); commencement 2015-06-01 to the clock's 2026-12-02 is 138 months, band VIN_GE_60 (10 of 10); every
    # other factor has no data, so 30 % of the weight is scored, below min_scored_weight_pct 80: INCONCLUSIVE.
    case_id, out, _ = _run_on_store(conn, builder)
    assert out.status == AgentStatus.INCONCLUSIVE, out.errors
    risk = out.risk_assessment
    assert risk is not None
    assert risk.grade == RiskGrade.INCONCLUSIVE
    assert risk.thin_file is False
    assert (risk.score_points, risk.scored_weight_pct) == (30, 30)
    scored = {f.factor_code: (f.band_label, f.points) for f in risk.factors if f.points}
    assert scored == {"BUREAU_SCORE_F": ("BS_GE_750", 20), "VINTAGE_F": ("VIN_GE_60", 10)}
    codes = sorted(f.code for f in out.findings)
    assert codes == ["RISK_INCONCLUSIVE"]
    assert out.findings[0].params["scored_weight_pct"] == 30
    assert {
        "MISSING_SOURCE:FRAUD_CRITICAL_COUNT",
        "MISSING_METRIC:ABB",
        "NO_EVIDENCE:BUREAU_DPD30_12M",
        "UNCHECKED:UDYAM_VALID:ENTERPRISE_CLASS",
    } <= set(out.missing)
    metrics = {m.code: m.value for m in out.metrics}
    assert metrics == {
        "KYC_MATCH": 1,
        "UDYAM_VALID": None,
    }  # Udyam: format passes, class and PAN unchecked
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
