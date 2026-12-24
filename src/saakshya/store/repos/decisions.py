"""The `decisions` repository. Owner: Nikhil. Allowed imports: contracts, stdlib only."""

from __future__ import annotations

import sqlite3

from saakshya.contracts.decision import Decision


def insert_decision(conn: sqlite3.Connection, decision: Decision) -> None:
    """Must run inside the caller's transaction. `idempotency_key` is `UNIQUE`; the caller
    (`store.decisions.finalize_decision`) is responsible for checking for an existing row with
    the same key before calling this — this function does not itself de-duplicate."""
    conn.execute(
        "INSERT INTO decisions (decision_id, case_id, kind, case_version, run_no, "
        "proposal_hash, cam_hash, reason_text, idempotency_key, decided_by, decided_by_role, "
        "decided_at, payload_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            decision.decision_id,
            decision.case_id,
            decision.kind.value,
            decision.case_version,
            decision.run_no,
            decision.proposal_hash,
            decision.cam_hash,
            decision.reason_text,
            decision.idempotency_key,
            decision.decided_by,
            decision.decided_by_role.value,
            decision.decided_at.isoformat(),
            decision.model_dump_json(),
        ),
    )


def get_by_idempotency_key(conn: sqlite3.Connection, idempotency_key: str) -> Decision | None:
    row = conn.execute(
        "SELECT payload_json FROM decisions WHERE idempotency_key = ?", (idempotency_key,)
    ).fetchone()
    return Decision.model_validate_json(row["payload_json"]) if row is not None else None


def has_any(conn: sqlite3.Connection, case_id: str) -> bool:
    """Was anything ever decided on this case, in any run?"""
    row = conn.execute("SELECT 1 FROM decisions WHERE case_id = ? LIMIT 1", (case_id,)).fetchone()
    return row is not None


def latest_for_case(conn: sqlite3.Connection, case_id: str) -> Decision | None:
    row = conn.execute(
        "SELECT payload_json FROM decisions WHERE case_id = ? ORDER BY run_no DESC LIMIT 1",
        (case_id,),
    ).fetchone()
    return None if row is None else Decision.model_validate_json(row["payload_json"])


def get_for_run(conn: sqlite3.Connection, case_id: str, run_no: int) -> Decision | None:
    """The decision already recorded for this `(case_id, run_no)`, if any — at most one ever
    exists (migration `0004_one_decision_per_run.sql`'s `UNIQUE` index backs this). Used by
    `finalize_decision` to refuse a second decision for a run even when a late/duplicate worker
    has resurrected the case back to `AWAITING_APPROVAL` (DECISIONS_LOG, 2026-12-03)."""
    row = conn.execute(
        "SELECT payload_json FROM decisions WHERE case_id = ? AND run_no = ?", (case_id, run_no)
    ).fetchone()
    return Decision.model_validate_json(row["payload_json"]) if row is not None else None
