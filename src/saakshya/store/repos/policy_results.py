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


def replace_policy_results(
    conn: sqlite3.Connection,
    case_id: CaseId,
    run_no: int,
    results: tuple[PolicyResult, ...],
    *,
    at: datetime,
) -> tuple[tuple[str, str], ...]:
    """Item 13 (3 Dec 2026 session): delete only the rows for `(case_id, run_no)` whose
    `rule_id` is in `results`, then insert `results` — rows for other rules in the same run
    are untouched. Caller (`agent_writer.write_policy_results`) wraps this in its own
    transaction. Returns `(rule_id, old_outcome)` for every rule that existed before and was
    replaced, so the caller can audit each one."""

    rule_ids = [result.rule_id for result in results]
    placeholders = ",".join("?" * len(rule_ids))
    rows = conn.execute(
        f"SELECT rule_id, payload_json FROM policy_results WHERE case_id = ? AND run_no = ? "  # noqa: S608
        f"AND rule_id IN ({placeholders})",
        (case_id, run_no, *rule_ids),
    ).fetchall()
    replaced = tuple(
        (row["rule_id"], PolicyResult.model_validate_json(row["payload_json"]).outcome)
        for row in rows
    )

    conn.execute(
        f"DELETE FROM policy_results WHERE case_id = ? AND run_no = ? "  # noqa: S608
        f"AND rule_id IN ({placeholders})",
        (case_id, run_no, *rule_ids),
    )
    for result in results:
        conn.execute(
            "INSERT INTO policy_results (case_id, run_no, rule_id, payload_json, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (case_id, run_no, result.rule_id, result.model_dump_json(), at.isoformat()),
        )
    return replaced


def list_policy_results(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int
) -> tuple[PolicyResult, ...]:
    rows = conn.execute(
        "SELECT payload_json FROM policy_results WHERE case_id = ? AND run_no = ?",
        (case_id, run_no),
    ).fetchall()
    return tuple(PolicyResult.model_validate_json(row["payload_json"]) for row in rows)
