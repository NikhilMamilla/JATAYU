"""The `risk_assessments` repository. Owner: Nikhil. Allowed imports: contracts, stdlib only."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from saakshya.contracts.ids import CaseId
from saakshya.contracts.risk import RiskAssessment


def insert_risk_assessment(
    conn: sqlite3.Connection, risk_assessment: RiskAssessment, *, at: datetime
) -> bool:
    """One `RiskAssessment` per `(case_id, run_no)` (the table's primary key); idempotent.
    Must run inside the caller's transaction."""
    cursor = conn.execute(
        "INSERT OR IGNORE INTO risk_assessments (case_id, run_no, payload_json, created_at) "
        "VALUES (?, ?, ?, ?)",
        (
            risk_assessment.case_id,
            risk_assessment.run_no,
            risk_assessment.model_dump_json(),
            at.isoformat(),
        ),
    )
    return cursor.rowcount > 0


def get_risk_assessment(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int
) -> RiskAssessment | None:
    row = conn.execute(
        "SELECT payload_json FROM risk_assessments WHERE case_id = ? AND run_no = ?",
        (case_id, run_no),
    ).fetchone()
    return RiskAssessment.model_validate_json(row["payload_json"]) if row is not None else None


def get_risk_assessment_payload(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int
) -> str | None:
    row = conn.execute(
        "SELECT payload_json FROM risk_assessments WHERE case_id = ? AND run_no = ?",
        (case_id, run_no),
    ).fetchone()
    return row["payload_json"] if row is not None else None


def replace_risk_assessment(
    conn: sqlite3.Connection, risk_assessment: RiskAssessment, *, at: datetime
) -> None:
    """Overwrite the one row for `(case_id, run_no)`. Must run inside the caller's
    transaction."""
    conn.execute(
        "UPDATE risk_assessments SET payload_json = ?, created_at = ? "
        "WHERE case_id = ? AND run_no = ?",
        (
            risk_assessment.model_dump_json(),
            at.isoformat(),
            risk_assessment.case_id,
            risk_assessment.run_no,
        ),
    )
