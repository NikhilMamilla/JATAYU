"""The `ledger_drafts` repository: the mock ledger. S-5 — no payout path: `status` is always
`'DRAFT'` or `'SANCTIONED'` (the table's own CHECK constraint), never anything else.

Owner: Nikhil. Allowed imports: contracts, stdlib only. No contract type exists for this row
(it is not shared between members); `status`/`payload_json` are plain store-internal fields.
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime

from saakshya.contracts.ids import CaseId

_ALLOWED_STATUSES = ("DRAFT", "SANCTIONED")


def insert_ledger_draft(
    conn: sqlite3.Connection,
    *,
    case_id: CaseId,
    run_no: int,
    proposal_payload_json: str,
    status: str,
    at: datetime,
) -> str:
    """Insert one ledger draft row tied to a proposal's own JSON and return its `draft_id`.
    `status` must be `'DRAFT'` or `'SANCTIONED'` (enforced here AND by the table's CHECK
    constraint — defence in depth for S-5). Must run inside the caller's transaction."""
    if status not in _ALLOWED_STATUSES:
        raise ValueError(
            f"ledger draft status must be one of {_ALLOWED_STATUSES!r}, got {status!r}"
        )
    draft_id = f"LEDGER-{uuid.uuid4().hex[:10].upper()}"
    conn.execute(
        "INSERT INTO ledger_drafts (draft_id, case_id, run_no, payload_json, status, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (draft_id, case_id, run_no, proposal_payload_json, status, at.isoformat()),
    )
    return draft_id
