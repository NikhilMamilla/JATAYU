"""The `policy_results` repository. Owner: Nikhil. Allowed imports: contracts, stdlib only.

No `AgentWriter` method writes `PolicyResult` either (not in the current five-method protocol);
exists so `lifecycle.get_review_packet` can read them once the policy engine (W1-09/Saket) has
a writer of its own.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from saakshya.contracts.ids import CaseId
from saakshya.contracts.policy import PolicyResult


def insert_policy_result(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int, result: PolicyResult, *, at: datetime
) -> bool:
    cursor = conn.execute(
        "INSERT OR IGNORE INTO policy_results (case_id, run_no, rule_id, payload_json, "
        "created_at) VALUES (?, ?, ?, ?, ?)",
        (case_id, run_no, result.rule_id, result.model_dump_json(), at.isoformat()),
    )
    return cursor.rowcount > 0


def list_policy_results(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int
) -> tuple[PolicyResult, ...]:
    rows = conn.execute(
        "SELECT payload_json FROM policy_results WHERE case_id = ? AND run_no = ?",
        (case_id, run_no),
    ).fetchall()
    return tuple(PolicyResult.model_validate_json(row["payload_json"]) for row in rows)
