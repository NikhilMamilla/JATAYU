"""T-CR-40..43: the real Credit-Risk agent against the real store (in-memory SQLite) on scenarios A, B, C exactly
as generated: no test input. Rishith. All data is synthetic.

What this shows honestly: the agent alone, with no Cash-Flow or Fraud output (and a bureau report without
report-date evidence, a Udyam record without enterprise-class or PAN evidence), cannot grade any scenario. It says so
(INCONCLUSIVE, with reasons) instead of guessing, and every record it writes is accepted by the store. The thin-file
and Udyam-format gaps were closed by W2-SW-12 (generator 0.2.0), and the bureau DPD, utilisation and enquiry evidence
by generator 0.3.0 (R-RS-03). Through the real graph, with Cash-Flow and Fraud output, A and C now grade.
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
    lifecycle.begin_run(conn, clock, case_id, 1, policy_hash="a" * 64, request_id="req-cr-1")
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
    # the old Udyam gap (the number is now in the portal format, and the application cites its name and PAN);
    # W3-NK-03 added field evidence for the Udyam PAN and enterprise class, so UDYAM_VALID is fully checked.
    # Generator 0.3.0 (R-RS-03) cites the bureau's DPD, utilisation and enquiry fields. Expected from
    # config/scoring/scorecard_v1.yaml, standard card, with A's and C's bureau values: score 760 is BS_GE_750 (20 of
    # 20); 0 DPD30 is DPD30_0 (15 of 15); 0 DPD90 is DPD90_0 (10 of 10); utilisation 2000 bp is UTIL_LT_30 (5 of 5);
    # 1 enquiry is ENQ_0_2 (5 of 5); commencement 2015-06-01 to the clock's 2026-12-02 is 138 months, VIN_GE_60
    # (10 of 10). The six cash-flow and fraud factors (35 %) have no data here, so 65 % of the weight is scored,
    # below min_scored_weight_pct 80: still INCONCLUSIVE, with RISK_INCONCLUSIVE.
    case_id, out, _ = _run_on_store(conn, builder)
    assert out.status == AgentStatus.INCONCLUSIVE, out.errors
    risk = out.risk_assessment
    assert risk is not None
    assert risk.grade == RiskGrade.INCONCLUSIVE
    assert risk.thin_file is False
    assert (risk.score_points, risk.scored_weight_pct) == (65, 65)
    scored = {f.factor_code: (f.band_label, f.points) for f in risk.factors if f.points}
    assert scored == {
        "BUREAU_SCORE_F": ("BS_GE_750", 20),
        "DPD30_12M_F": ("DPD30_0", 15),
        "DPD90_24M_F": ("DPD90_0", 10),
        "UTILISATION_F": ("UTIL_LT_30", 5),
        "ENQUIRIES_F": ("ENQ_0_2", 5),
        "VINTAGE_F": ("VIN_GE_60", 10),
    }
    codes = sorted(f.code for f in out.findings)
    assert codes == ["RISK_INCONCLUSIVE"]
    assert out.findings[0].params["scored_weight_pct"] == 65
    assert out.findings[0].params["min_scored_weight_pct"] == 80
    assert {
        "MISSING_SOURCE:FRAUD_CRITICAL_COUNT",
        "MISSING_METRIC:ABB",
    } <= set(out.missing)
    bureau_gaps = {
        "NO_EVIDENCE:BUREAU_DPD30_12M",
        "NO_EVIDENCE:BUREAU_DPD90_24M",
        "NO_EVIDENCE:BUREAU_UTILISATION_BP",
        "NO_EVIDENCE:BUREAU_ENQUIRIES_6M",
    }
    assert not bureau_gaps & set(out.missing)  # closed by generator 0.3.0
    metrics = {m.code: m.value for m in out.metrics}
    assert metrics == {
        "KYC_MATCH": 1,
        "UDYAM_VALID": 1,
    }  # Udyam: format, class and PAN all checked (W3-NK-03 gave class and PAN evidence)
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    assert reader.get_risk_assessment(case_id, 1) == out.risk_assessment
    assert sorted(f.code for f in reader.findings()) == codes


def test_t_cr_41_b_as_generated_has_identity_documents(conn: sqlite3.Connection) -> None:
    # generator 0.6.0: B carries the applicant's KYC pack and Udyam record (A's values)
    _, out, _ = _run_on_store(conn, build_scenario_b)
    assert {m.code: m.value for m in out.metrics} == {"KYC_MATCH": 1, "UDYAM_VALID": 1}
    assert "MISSING_SOURCE:UDYAM_RECORD" not in out.missing


def test_t_cr_41b_a_case_without_identity_documents_is_inconclusive(
    conn: sqlite3.Connection,
) -> None:
    # the absence case of the old T-CR-41: B with the KYC pack and the Udyam record taken out
    def build(seed: int) -> tuple[CaseBundle, object]:
        bundle, label = build_scenario_b(seed)
        bundle.kyc_packs = []
        bundle.udyam_records = []
        return bundle, label

    _, out, _ = _run_on_store(conn, build)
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
