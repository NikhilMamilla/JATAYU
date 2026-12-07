"""Not a test module: one passing HARD policy result for tests that seed an approvable case by
hand. Since W2-SK-10 a run with no policy results at all blocks APPROVE (E-DEC-006), so a
hand-seeded case must carry a real result, as a run that went through the Policy agent does."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from saakshya.contracts.enums import RuleKind
from saakshya.contracts.policy import PolicyResult
from saakshya.store.repos import policy_results


def passing_hard_result() -> PolicyResult:
    return PolicyResult(
        rule_id="RULE-SEED-PASS",
        outcome="PASS",
        kind=RuleKind.HARD,
        value_shown="1",
        threshold_shown="GTE 1",
        reason_code="PASS",
        clause_ref="POL-1.1",
        stage="PROPOSAL",
    )


def seed_passing_hard_result(
    conn: sqlite3.Connection, case_id: str, run_no: int, at: datetime
) -> None:
    policy_results.insert_policy_result(conn, case_id, run_no, passing_hard_result(), at=at)
