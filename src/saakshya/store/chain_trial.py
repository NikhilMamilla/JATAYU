"""Change one line of the audit trail in a copy that lives in memory, and see where the chain check stops.

The real log is only read. Two attackers are tried: one changes the line, the other also works out a new code for it."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from saakshya.contracts.audit import ActorKind, AuditAction, compute_audit_hash
from saakshya.store.audit_chain import _event_fields, verify_chain

CHANGED_TO: Final = "somebody-else"


@dataclass(frozen=True, slots=True)
class ChainTrial:
    events: int
    changed_seq: int
    action: str
    before: str | None
    after: str
    found_at: int | None
    """Where the check stops when only the line was changed."""
    found_at_with_new_code: int | None
    """Where it stops when the attacker also gave the line a fresh code. None for the last line: nothing follows it."""


def _copy(conn: sqlite3.Connection) -> sqlite3.Connection:
    """The log without its no-change triggers: the attacker is somebody who got past them."""
    table = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='audit_log'")
    copy = sqlite3.connect(":memory:")
    copy.row_factory = sqlite3.Row
    copy.execute(str(table.fetchone()[0]))
    rows = conn.execute("SELECT * FROM audit_log ORDER BY seq").fetchall()
    if rows:
        marks = ",".join("?" * len(rows[0]))
        copy.executemany(f"INSERT INTO audit_log VALUES ({marks})", [tuple(r) for r in rows])  # noqa: S608
    return copy


def try_to_change(conn: sqlite3.Connection, seq: int | None = None) -> ChainTrial | None:
    """None when there is no such line (or no log yet)."""
    copy = _copy(conn)
    try:
        seqs = [int(r["seq"]) for r in copy.execute("SELECT seq FROM audit_log ORDER BY seq")]
        if not seqs or (seq is not None and seq not in seqs):
            return None
        target = seq if seq is not None else seqs[len(seqs) // 2]
        row = copy.execute("SELECT * FROM audit_log WHERE seq=?", (target,)).fetchone()
        copy.execute("UPDATE audit_log SET actor_user_id=? WHERE seq=?", (CHANGED_TO, target))
        found = verify_chain(copy)
        fields = _event_fields(
            seq=target,
            action=AuditAction(row["action"]),
            actor_kind=ActorKind(row["actor_kind"]),
            actor_user_id=CHANGED_TO,
            case_id=row["case_id"],
            run_no=row["run_no"],
            subject_ref=row["subject_ref"],
            error_code=row["error_code"],
            request_id=row["request_id"],
            client_ip=row["client_ip"],
            at=datetime.fromisoformat(row["at"]),
        )
        copy.execute(
            "UPDATE audit_log SET hash=? WHERE seq=?",
            (compute_audit_hash(row["prev_hash"], fields), target),
        )
        return ChainTrial(
            events=len(seqs),
            changed_seq=target,
            action=row["action"],
            before=row["actor_user_id"],
            after=CHANGED_TO,
            found_at=found,
            found_at_with_new_code=verify_chain(copy),
        )
    finally:
        copy.close()
