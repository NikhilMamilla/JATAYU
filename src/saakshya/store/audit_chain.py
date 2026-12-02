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

import sqlite3
from datetime import datetime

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
        expected = compute_audit_hash(prev_hash, fields)
        if expected != row["hash"] or row["prev_hash"] != prev_hash:
            return int(row["seq"])
        prev_hash = row["hash"]
    return None
