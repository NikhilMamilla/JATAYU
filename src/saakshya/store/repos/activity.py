"""When each row of a run was written, in order: the log of what the agents did. A read only; the rows are the agents'
own (findings, figures, messages, rule results, the proposal, objections, the memo) and the documents Intake read."""

from __future__ import annotations

import sqlite3
from typing import Final, NamedTuple

from saakshya.contracts.ids import CaseId


class Written(NamedTuple):
    at: str
    agent: str
    kind: str
    code: str
    other: str


_SQL: Final = """
SELECT done_at, 'intake', 'DOCUMENT', doc_id, status FROM document_checkpoints WHERE case_id = :c AND run_no = :r
UNION ALL SELECT created_at, agent, 'FINDING', code, severity FROM findings WHERE case_id = :c AND run_no = :r
UNION ALL SELECT created_at, agent, 'FIGURE', code, '' FROM metrics WHERE case_id = :c AND run_no = :r
UNION ALL SELECT created_at, frm, 'MESSAGE', kind, to_agent FROM messages WHERE case_id = :c AND run_no = :r
UNION ALL SELECT created_at, 'credit_risk', 'GRADE', '', '' FROM risk_assessments WHERE case_id = :c AND run_no = :r
UNION ALL SELECT created_at, 'policy', 'RULE', rule_id, '' FROM policy_results WHERE case_id = :c AND run_no = :r
UNION ALL SELECT created_at, 'structuring', 'LOAN', '', '' FROM proposals WHERE case_id = :c AND run_no = :r
UNION ALL SELECT created_at, 'challenger', 'OBJECTION', code, owner_agent FROM objections WHERE case_id = :c AND run_no = :r
UNION ALL SELECT created_at, 'cam_writer', 'MEMO', '', '' FROM cam_versions WHERE case_id = :c AND run_no = :r
ORDER BY 1
"""


def list_written(conn: sqlite3.Connection, case_id: CaseId, run_no: int) -> list[Written]:
    return [Written(*row) for row in conn.execute(_SQL, {"c": case_id, "r": run_no})]


def run_times(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int
) -> tuple[str | None, str | None]:
    """(started, finished) of the run, as stored."""
    row = conn.execute(
        "SELECT started_at, finished_at FROM runs WHERE case_id = ? AND run_no = ?",
        (case_id, run_no),
    ).fetchone()
    return (None, None) if row is None else (row[0], row[1])
