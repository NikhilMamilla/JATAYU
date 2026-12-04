"""The `proposals` repository. Owner: Nikhil. Allowed imports: contracts, stdlib only.

No `AgentWriter` method writes `LoanProposal` (it is not in `contracts.ports.AgentWriter`'s
current five methods); this repo exists so `lifecycle.get_review_packet` can read the latest
proposal once Structuring (W1-09/Saket) has a writer of its own.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from saakshya.contracts.ids import CaseId
from saakshya.contracts.proposal import LoanProposal


def insert_proposal(conn: sqlite3.Connection, proposal: LoanProposal, *, at: datetime) -> bool:
    """Idempotent on `proposal_id`. Must run inside the caller's transaction."""
    cursor = conn.execute(
        "INSERT OR IGNORE INTO proposals (proposal_id, case_id, run_no, proposal_hash, "
        "payload_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (
            proposal.proposal_id,
            proposal.case_id,
            proposal.run_no,
            proposal.proposal_hash,
            proposal.model_dump_json(),
            at.isoformat(),
        ),
    )
    return cursor.rowcount > 0


def latest_proposal(conn: sqlite3.Connection, case_id: CaseId, run_no: int) -> LoanProposal | None:
    row = conn.execute(
        "SELECT payload_json FROM proposals WHERE case_id = ? AND run_no = ? "
        "ORDER BY created_at DESC LIMIT 1",
        (case_id, run_no),
    ).fetchone()
    return LoanProposal.model_validate_json(row["payload_json"]) if row is not None else None


def list_proposals(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int
) -> tuple[LoanProposal, ...]:
    """Every proposal written for this run, oldest first (CCR-002 item 12: `CaseReader
    .proposals()`)."""
    rows = conn.execute(
        "SELECT payload_json FROM proposals WHERE case_id = ? AND run_no = ? ORDER BY created_at",
        (case_id, run_no),
    ).fetchall()
    return tuple(LoanProposal.model_validate_json(row["payload_json"]) for row in rows)
