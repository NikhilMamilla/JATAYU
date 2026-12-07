"""T-PAG-20..22: `RISK_GRADE_AVAILABLE` is True only for a real grade (Nikhil, 6 Dec).

Rule POL-RSK-001 (HARD, SYNTHETIC, "a risk grade must be available") judges that fact. An
assessment whose grade is INCONCLUSIVE exists in the store but is not a grade, so the fact must
be False and the rule must FAIL, which blocks like any HARD failure."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from typing import Any

import pytest
from tests.orchestrator.conftest import FakeClock
from tests.policy.test_policy_agent import RUN_NO, _bundle, _setup, _stored

from saakshya.agents.policy import agent as policy_agent
from saakshya.agents.policy.case_facts import build_pre_structuring_facts
from saakshya.contracts.enums import AgentName, FactBasis
from saakshya.contracts.risk import RiskAssessment, RiskFactorResult, RiskFactorStatus, RiskGrade
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def _assessment(case_id: str, ev: str, grade: RiskGrade) -> RiskAssessment:
    factor = RiskFactorResult(
        factor_code="BUREAU_SCORE",
        fact_code="BUREAU_SCORE",
        observed_text="720",
        band_label="GOOD",
        points=20,
        max_points=20,
        status=RiskFactorStatus.OK,
        ev_ids=(ev,),
    )
    return RiskAssessment(
        case_id=case_id,
        run_no=RUN_NO,
        agent=AgentName.CREDIT_RISK,
        grade=grade,
        score_points=20,
        max_points=20,
        scored_weight_pct=100,
        thin_file=False,
        scorecard_id="standard",
        scorecard_version="1.0.0",
        scorecard_hash="b" * 64,
        factors=(factor,),
        basis=FactBasis.CALCULATED,
    )


def _with_grade(conn: sqlite3.Connection, grade: RiskGrade | None) -> tuple[Any, Any]:
    clock = FakeClock()
    ctx, inp, bundle = _setup(conn, clock)
    if grade is not None:
        ev = bundle.bank_statements[0].transactions[0].ev_id
        StoreAgentWriter(
            conn,
            clock,
            StoreEvidenceResolver(conn),
            case_id=inp.case_id,
            run_no=RUN_NO,
            agent=AgentName.CREDIT_RISK,
        ).write_risk_assessment(_assessment(inp.case_id, ev, grade))
    return ctx, inp


def _fact(ctx: Any, inp: Any) -> object:
    facts, _ev = build_pre_structuring_facts(
        ctx.case, inp.case_id, inp.run_no, ctx.clock.now().date()
    )
    return facts["RISK_GRADE_AVAILABLE"]


def test_t_pag_20_an_inconclusive_assessment_is_not_a_grade_and_the_hard_rule_fails(
    conn: sqlite3.Connection,
) -> None:
    ctx, inp = _with_grade(conn, RiskGrade.INCONCLUSIVE)
    assert ctx.case.get_risk_assessment(inp.case_id, inp.run_no) is not None  # it exists...
    assert _fact(ctx, inp) is False  # ...but is not a grade
    policy_agent.make_run(_bundle())(ctx, inp)
    outcome, value = _stored(conn, inp.case_id)["POL-RSK-001"]
    assert outcome == "FAIL"
    assert value.lower() == "false"


def test_t_pag_21_a_real_grade_makes_the_fact_true_and_the_rule_pass(
    conn: sqlite3.Connection,
) -> None:
    ctx, inp = _with_grade(conn, RiskGrade.B)
    assert _fact(ctx, inp) is True
    policy_agent.make_run(_bundle())(ctx, inp)
    assert _stored(conn, inp.case_id)["POL-RSK-001"][0] == "PASS"


def test_t_pag_22_no_assessment_at_all_is_still_false_and_fails(conn: sqlite3.Connection) -> None:
    ctx, inp = _with_grade(conn, None)
    assert _fact(ctx, inp) is False
    policy_agent.make_run(_bundle())(ctx, inp)
    assert _stored(conn, inp.case_id)["POL-RSK-001"][0] == "FAIL"
