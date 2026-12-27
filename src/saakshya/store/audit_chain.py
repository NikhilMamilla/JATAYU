"""The append-only, hash-chained audit log: `append_event` and `verify_chain`. master.md 8.4.

Owner: Nikhil. Allowed imports: contracts, stdlib only.

`event_fields` (what actually goes into `contracts.audit.compute_audit_hash`) is exactly the
ten JSON-primitive fields `tests/contracts/test_audit.py` uses in its own golden-hash fixture:
`seq, action, actor_kind, actor_user_id, case_id, run_no, subject_ref, error_code, request_id,
client_ip, at` (with `at` as an ISO-8601 string) — chosen to match that existing convention
exactly, not invented independently. `prev_hash` is the previous row's `hash` (the global chain,
ordered by `seq`); the first event in the log has `prev_hash = None`, which `compute_audit_hash`
treats as `""` by its own documented algorithm — there is no separate genesis constant to define.
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal

from saakshya.contracts.audit import ActorKind, AuditAction, AuditEvent, compute_audit_hash
from saakshya.contracts.ids import CaseId
from saakshya.store.repos import audit_log
from saakshya.store.repos.audit_log import all_rows_in_order, last_row


def _event_fields(
    *,
    seq: int,
    action: AuditAction,
    actor_kind: ActorKind,
    actor_user_id: str | None,
    case_id: CaseId | None,
    run_no: int | None,
    subject_ref: str | None,
    error_code: str | None,
    request_id: str,
    client_ip: str | None,
    at: datetime,
) -> dict[str, str | int | bool | None]:
    return {
        "seq": seq,
        "action": action.value,
        "actor_kind": actor_kind.value,
        "actor_user_id": actor_user_id,
        "case_id": case_id,
        "run_no": run_no,
        "subject_ref": subject_ref,
        "error_code": error_code,
        "request_id": request_id,
        "client_ip": client_ip,
        "at": at.isoformat(),
    }


def append_event(
    conn: sqlite3.Connection,
    *,
    action: AuditAction,
    actor_kind: ActorKind,
    actor_user_id: str | None = None,
    case_id: CaseId | None = None,
    run_no: int | None = None,
    subject_ref: str | None = None,
    error_code: str | None = None,
    request_id: str,
    client_ip: str | None = None,
    at: datetime,
) -> AuditEvent:
    """Append one event to the global, hash-chained audit log. Must run inside the caller's
    `db.transaction()` — it does not commit, so an audit write rolls back together with the
    state change it records (master.md 8.4's fault-injection requirement). `seq` is the next
    row's autoincrement value; `prev_hash` is the previous row's `hash`, or `None` for the
    first event ever written."""
    previous = last_row(conn)
    prev_hash = previous["hash"] if previous is not None else None
    next_seq = (previous["seq"] + 1) if previous is not None else 1
    fields = _event_fields(
        seq=next_seq,
        action=action,
        actor_kind=actor_kind,
        actor_user_id=actor_user_id,
        case_id=case_id,
        run_no=run_no,
        subject_ref=subject_ref,
        error_code=error_code,
        request_id=request_id,
        client_ip=client_ip,
        at=at,
    )
    hash_ = compute_audit_hash(prev_hash, fields)
    seq = audit_log.insert_row(
        conn,
        action=action,
        actor_kind=actor_kind,
        actor_user_id=actor_user_id,
        case_id=case_id,
        run_no=run_no,
        subject_ref=subject_ref,
        error_code=error_code,
        request_id=request_id,
        client_ip=client_ip,
        prev_hash=prev_hash,
        hash_=hash_,
        at=at.isoformat(),
    )
    if seq != next_seq:  # pragma: no cover - defensive: AUTOINCREMENT must agree with our seq
        raise RuntimeError(f"audit_log seq mismatch: expected {next_seq}, got {seq}")
    return AuditEvent(
        seq=seq,
        action=action,
        actor_kind=actor_kind,
        actor_user_id=actor_user_id,
        case_id=case_id,
        run_no=run_no,
        subject_ref=subject_ref,
        error_code=error_code,
        request_id=request_id,
        client_ip=client_ip,
        prev_hash=prev_hash,
        hash=hash_,
        at=at,
    )


def verify_chain(conn: sqlite3.Connection) -> int | None:
    """Re-compute every row's hash from its own fields and compare to what is stored. Returns
    `None` if the whole chain is intact, or the `seq` of the first row whose stored `hash`
    does not match its recomputed hash (a break: either that row was tampered with, or an
    earlier row's `prev_hash` link was)."""
    prev_hash: str | None = None
    for row in all_rows_in_order(conn):
        try:
            fields = _event_fields(
                seq=row["seq"],
                action=AuditAction(row["action"]),
                actor_kind=ActorKind(row["actor_kind"]),
                actor_user_id=row["actor_user_id"],
                case_id=row["case_id"],
                run_no=row["run_no"],
                subject_ref=row["subject_ref"],
                error_code=row["error_code"],
                request_id=row["request_id"],
                client_ip=row["client_ip"],
                at=datetime.fromisoformat(row["at"]),
            )
        except (TypeError, ValueError):  # no action, actor or time that we ever write
            return int(row["seq"])
        expected = compute_audit_hash(prev_hash, fields)
        if expected != row["hash"] or row["prev_hash"] != prev_hash:
            return int(row["seq"])
        prev_hash = row["hash"]
    return None


CHECKPOINT_FORMAT: Final = "saakshya-audit-checkpoint-1"


@dataclass(frozen=True, slots=True)
class Checkpoint:
    """The last line of the log at one moment. Kept outside the database, it shows later that lines were cut off the
    end or that the whole log was sealed again. The chain alone cannot show that. It protects only what was written
    before it was taken."""

    seq: int
    hash: str
    count: int
    taken_at: datetime

    def to_json(self) -> str:
        return json.dumps(
            {
                "format": CHECKPOINT_FORMAT,
                "seq": self.seq,
                "hash": self.hash,
                "count": self.count,
                "taken_at": self.taken_at.isoformat(),
            },
            indent=2,
        )

    @classmethod
    def from_json(cls, text: str) -> Checkpoint:
        """Read a file that a person kept. ValueError when it is not a checkpoint."""
        data = json.loads(text)
        if not isinstance(data, dict) or data.get("format") != CHECKPOINT_FORMAT:
            raise ValueError("not a checkpoint of the audit trail")
        seq, count, hash_, at = (data.get(k) for k in ("seq", "count", "hash", "taken_at"))
        if type(seq) is not int or type(count) is not int or seq < 0 or count < 0:
            raise ValueError("the checkpoint has no valid line number or count")
        empty = (seq, count, hash_) == (0, 0, "")
        if not isinstance(hash_, str) or not (
            empty or (seq > 0 and count > 0 and re.fullmatch(r"[0-9a-f]{64}", hash_))
        ):
            raise ValueError("the checkpoint has no valid seal")
        if not isinstance(at, str):
            raise ValueError("the checkpoint has no time")
        return cls(seq=seq, hash=hash_, count=count, taken_at=datetime.fromisoformat(at))


@dataclass(frozen=True, slots=True)
class CheckpointResult:
    status: Literal["OK", "TRUNCATED", "CHANGED", "BROKEN"]
    seq: int | None = None
    """BROKEN: the first line that does not fit. TRUNCATED: the last line there is. CHANGED: the checkpoint's line."""


def checkpoint(conn: sqlite3.Connection, at: datetime) -> Checkpoint:
    """One statement, so the count and the last line are of the same moment while others write."""
    row = conn.execute(
        "SELECT seq, hash, (SELECT COUNT(*) FROM audit_log) AS n FROM audit_log ORDER BY seq DESC LIMIT 1"
    ).fetchone()
    if row is None:
        return Checkpoint(seq=0, hash="", count=0, taken_at=at)
    return Checkpoint(seq=row["seq"], hash=row["hash"], count=row["n"], taken_at=at)


def check_against(conn: sqlite3.Connection, taken: Checkpoint) -> CheckpointResult:
    """Is every line that the checkpoint covers still there and the same? Later lines are fine."""
    broken = verify_chain(conn)
    if broken is not None:
        return CheckpointResult("BROKEN", broken)
    last = last_row(conn)
    last_seq = 0 if last is None else int(last["seq"])
    if last_seq < taken.seq:
        return CheckpointResult("TRUNCATED", last_seq)
    row = conn.execute(
        "SELECT (SELECT hash FROM audit_log WHERE seq = ?) AS hash, COUNT(*) AS n FROM audit_log WHERE seq <= ?",
        (taken.seq, taken.seq),
    ).fetchone()
    if (row["hash"] or "") != taken.hash or row["n"] != taken.count:
        return CheckpointResult("CHANGED", taken.seq)
    return CheckpointResult("OK")
