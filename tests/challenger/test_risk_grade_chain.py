"""T-CHL-35: an INCONCLUSIVE risk assessment reaches the officer as `CHK_POLICY_HARD`.

The chain, through the real store: Credit Risk writes an INCONCLUSIVE assessment, Policy judges
`RISK_GRADE_AVAILABLE` False so the HARD rule POL-RSK-001 FAILs, and the Challenger raises
`CHK_POLICY_HARD` for that rule (CRITICAL, HARD, blocks approval). Needs the fix in
`agents/policy/case_facts.py` (PR for the Policy pass 2 branch) and the checklist (PR #89)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest
from tests.policy.test_policy_agent import _bundle
from tests.policy.test_risk_grade_fact import _with_grade

from saakshya.agents.challenger.checklist import ChecklistInputs, run_checklist
from saakshya.agents.policy import agent as policy_agent
from saakshya.contracts.enums import AgentName, BlockerClass, Severity
from saakshya.contracts.review import objection_blocks_approval
from saakshya.contracts.risk import RiskGrade
from saakshya.store.db import connect_and_migrate

pytestmark = pytest.mark.unit


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def _rsk_objections(conn: sqlite3.Connection, grade: RiskGrade) -> list:
    ctx, inp = _with_grade(conn, grade)
    policy_agent.make_run(_bundle())(ctx, inp)
    out = run_checklist(
        ChecklistInputs(
            case_id=inp.case_id,
            run_no=inp.run_no,
            policy_results=ctx.case.policy_results(),
            bundle=_bundle(),
        )
    )
    return [o for o in out if o.code == "CHK_POLICY_HARD" and "POL-RSK-001" in o.summary]


def test_t_chl_35_inconclusive_assessment_gives_chk_policy_hard(conn: sqlite3.Connection) -> None:
    found = _rsk_objections(conn, RiskGrade.INCONCLUSIVE)
    assert len(found) == 1
    assert (found[0].severity, found[0].blocker_class) == (Severity.CRITICAL, BlockerClass.HARD)
    assert found[0].owner_agent is AgentName.POLICY
    assert objection_blocks_approval(found[0])


def test_t_chl_36_a_real_grade_raises_nothing_for_that_rule(conn: sqlite3.Connection) -> None:
    assert _rsk_objections(conn, RiskGrade.B) == []
