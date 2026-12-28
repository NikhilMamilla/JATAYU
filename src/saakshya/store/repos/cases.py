"""The `cases` and `runs` repositories: case read-model rows and run rows.

Owner: Nikhil. Allowed imports: contracts, stdlib only.
"""

from __future__ import annotations

import sqlite3
import unicodedata
from dataclasses import dataclass
from datetime import datetime

from saakshya.contracts.case import CaseRecord
from saakshya.contracts.enums import CaseStatus
from saakshya.contracts.ids import CaseId, RunId

_APPLICANT_NAME_MAX_CHARS = 100
_REMOVED_UNICODE_CATEGORIES = frozenset({"Cc", "Cf", "Cs"})


def _sanitize_applicant_name(name: str) -> str | None:
    """CCR-005 item 2 (request 5a): same approach as CCR-001 J1's document display-name
    sanitiser (control and bidirectional-override characters stripped, whitespace collapsed,
    length capped), applied to the officer-entered applicant name. `store` cannot import
    `ingestion.validate.filename` (layering), so this is its own small copy, without that
    function's filename-specific path-stripping and extension-preserving truncation."""
    text = unicodedata.normalize("NFC", name)
    text = "".join(" " if ch.isspace() else ch for ch in text)
    text = "".join(ch for ch in text if unicodedata.category(ch) not in _REMOVED_UNICODE_CATEGORIES)
    text = " ".join(text.split())
    return text[:_APPLICANT_NAME_MAX_CHARS] or None


def insert_case(
    conn: sqlite3.Connection,
    *,
    case_id: CaseId,
    applicant_name: str,
    created_by: str,
    synthetic: bool,
    at: datetime,
) -> CaseRecord:
    """Insert a new case in `DRAFT` status with `case_version = 1`. Must run inside the
    caller's transaction."""
    conn.execute(
        "INSERT INTO cases "
        "(case_id, applicant_name, status, case_version, current_run_no, policy_hash, "
        "created_by, synthetic, created_at, updated_at) "
        "VALUES (?, ?, ?, 1, NULL, NULL, ?, ?, ?, ?)",
        (
            case_id,
            applicant_name,
            CaseStatus.DRAFT.value,
            created_by,
            int(synthetic),
            at.isoformat(),
            at.isoformat(),
        ),
    )
    record = get_case(conn, case_id)
    if record is None:  # pragma: no cover - defensive, cannot happen after a successful insert
        raise RuntimeError(f"case {case_id!r} not found immediately after insert")
    return record


def get_case(conn: sqlite3.Connection, case_id: CaseId) -> CaseRecord | None:
    """None for an unknown case and for a removed one (migration 0008)."""
    row = conn.execute(
        "SELECT * FROM cases WHERE case_id = ? AND removed_at IS NULL", (case_id,)
    ).fetchone()
    if row is None:
        return None
    return _row_to_record(row)


def created_by(conn: sqlite3.Connection, case_id: CaseId) -> str | None:
    """Who created the case (a user id, or `synthetic` for a seeded fixture), or None if there is no such case."""
    row = conn.execute("SELECT created_by FROM cases WHERE case_id = ?", (case_id,)).fetchone()
    return None if row is None else str(row["created_by"])


def list_cases(
    conn: sqlite3.Connection,
    *,
    limit: int = 100,
    offset: int = 0,
    status: CaseStatus | None = None,
) -> tuple[CaseRecord, ...]:
    """Newest first. `status=None` gives every status."""
    rows = conn.execute(
        "SELECT * FROM cases WHERE removed_at IS NULL AND (?1 IS NULL OR status = ?1) "
        "ORDER BY created_at DESC LIMIT ?2 OFFSET ?3",
        (status, limit, offset),
    ).fetchall()
    return tuple(_row_to_record(row) for row in rows)


def count_cases(conn: sqlite3.Connection, *, status: CaseStatus | None = None) -> int:
    """How many cases `list_cases` has in all, for the same `status`."""
    row = conn.execute(
        "SELECT COUNT(*) FROM cases WHERE removed_at IS NULL AND (?1 IS NULL OR status = ?1)",
        (status,),
    ).fetchone()
    return int(row[0])


def mark_removed(
    conn: sqlite3.Connection, case_id: CaseId, *, removed_by: str, at: datetime
) -> None:
    """Take a case off every read. The row stays. Must run inside the caller's transaction."""
    conn.execute(
        "UPDATE cases SET removed_at = ?, removed_by = ? WHERE case_id = ? AND removed_at IS NULL",
        (at.isoformat(), removed_by, case_id),
    )


def update_case_status(
    conn: sqlite3.Connection,
    *,
    case_id: CaseId,
    status: CaseStatus,
    current_run_no: int | None,
    at: datetime,
) -> CaseRecord:
    """Set `status`/`current_run_no`, bump `case_version`, and stamp `updated_at`. Must run
    inside the caller's transaction."""
    conn.execute(
        "UPDATE cases SET status = ?, current_run_no = ?, case_version = case_version + 1, "
        "updated_at = ? WHERE case_id = ?",
        (status.value, current_run_no, at.isoformat(), case_id),
    )
    record = get_case(conn, case_id)
    if record is None:
        raise ValueError(f"no such case: {case_id!r}")
    return record


def _row_to_record(row: sqlite3.Row) -> CaseRecord:
    return CaseRecord(
        case_id=row["case_id"],
        status=CaseStatus(row["status"]),
        case_version=row["case_version"],
        current_run_no=row["current_run_no"],
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
        synthetic=bool(row["synthetic"]),
        applicant_name=_sanitize_applicant_name(row["applicant_name"]),
    )


def insert_run(
    conn: sqlite3.Connection,
    *,
    run_id: RunId,
    case_id: CaseId,
    run_no: int,
    status: str,
    policy_hash: str | None,
    at: datetime,
) -> None:
    conn.execute(
        "INSERT INTO runs (run_id, case_id, run_no, status, started_at, finished_at, "
        "policy_hash, model_digest) VALUES (?, ?, ?, ?, ?, NULL, ?, NULL)",
        (run_id, case_id, run_no, status, at.isoformat(), policy_hash),
    )


def latest_run_no(conn: sqlite3.Connection, case_id: CaseId) -> int | None:
    row = conn.execute("SELECT MAX(run_no) AS v FROM runs WHERE case_id = ?", (case_id,)).fetchone()
    return row["v"] if row is not None and row["v"] is not None else None


@dataclass(frozen=True)
class RunRow:
    """One `runs` row. Store-internal, like `jobs.Job`: no shared contract type names a run's
    own row shape (only `CaseState`, the orchestrator's in-memory graph state, is a contract)."""

    run_id: RunId
    case_id: CaseId
    run_no: int
    status: str
    started_at: datetime
    finished_at: datetime | None
    policy_hash: str | None
    model_digest: str | None


def get_run(conn: sqlite3.Connection, case_id: CaseId, run_no: int) -> RunRow | None:
    row = conn.execute(
        "SELECT * FROM runs WHERE case_id = ? AND run_no = ?", (case_id, run_no)
    ).fetchone()
    if row is None:
        return None
    return RunRow(
        run_id=row["run_id"],
        case_id=row["case_id"],
        run_no=row["run_no"],
        status=row["status"],
        started_at=datetime.fromisoformat(row["started_at"]),
        finished_at=datetime.fromisoformat(row["finished_at"]) if row["finished_at"] else None,
        policy_hash=row["policy_hash"],
        model_digest=row["model_digest"],
    )


def update_run_status(
    conn: sqlite3.Connection,
    *,
    case_id: CaseId,
    run_no: int,
    status: str,
    at: datetime,
    finished: bool = False,
    policy_hash: str | None = None,
) -> None:
    """Set a run's `status`, and optionally stamp `finished_at` and/or pin `policy_hash`. A
    `None` `finished`/`policy_hash` parameter here means "leave the existing column value
    alone", not "clear it" — SQLite's `COALESCE` picks the existing value when the parameter
    is `NULL`."""
    conn.execute(
        "UPDATE runs SET status = ?, finished_at = COALESCE(?, finished_at), "
        "policy_hash = COALESCE(?, policy_hash) WHERE case_id = ? AND run_no = ?",
        (status, at.isoformat() if finished else None, policy_hash, case_id, run_no),
    )
