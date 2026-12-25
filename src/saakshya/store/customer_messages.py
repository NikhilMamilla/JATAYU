"""A message to the customer: who may send it, when, and that it goes out once.

Owner: Nikhil. Allowed imports: contracts, stdlib only.

`begin` stores the message as SENDING and commits BEFORE the mail server is called; `finish` closes it. Between the two
a crash leaves a SENDING row, and a message is never sent again from it. Only a message that the mail server took is
written to the audit trail (`CUSTOMER_MESSAGE_SENT`), without its text and without the address.
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime
from typing import Final

from saakshya.contracts.audit import ActorKind, AuditAction
from saakshya.contracts.enums import CaseStatus, Role
from saakshya.contracts.ids import CaseId
from saakshya.contracts.ports import Clock
from saakshya.store import audit_chain, db
from saakshya.store.repos import cases, users
from saakshya.store.repos import customer_messages as repo
from saakshya.store.repos.customer_messages import CustomerMessage, Kind, Status

KIND: Final[dict[CaseStatus, Kind]] = {
    CaseStatus.APPROVED: "APPROVED",
    CaseStatus.REJECTED: "REJECTED",
    CaseStatus.SENT_BACK: "SENT_BACK",
    CaseStatus.NEEDS_DOCS: "PAPERS",
}
"""What a case in this state can tell the customer. In every other state there is nothing to say yet."""
STALE_S: Final = 60
"""A message takes about 30 seconds at most. After this the server that sent it has stopped."""


class NothingToTellError(ValueError):
    """The case has no decision and does not wait for papers."""


class MayNotSendError(ValueError):
    """Only an officer or admin writes to a customer."""


class AddressChangedError(ValueError):
    """The address on the officer's screen is not the stored one."""


class KeyReusedError(ValueError):
    """The same key came with another message."""


def _check_role(conn: sqlite3.Connection, user_id: str) -> None:
    user = users.get_by_id(conn, user_id)
    if user is None or user.role not in (Role.OFFICER, Role.ADMIN):
        raise MayNotSendError("this role may not write to a customer")


def set_email(
    conn: sqlite3.Connection, clock: Clock, case_id: CaseId, email: str | None, *, by: str
) -> None:
    with db.transaction(conn):
        if cases.get_case(conn, case_id) is None:
            raise LookupError("no such case")
        repo.put_email(conn, case_id, email, by=by, at=clock.now().isoformat())


def is_stale(message: CustomerMessage, now: datetime) -> bool:
    """Still SENDING although every waiting time is over: the server stopped in the middle."""
    age = (now - datetime.fromisoformat(message.created_at)).total_seconds()
    return message.status == "SENDING" and age > STALE_S


def begin(
    conn: sqlite3.Connection,
    clock: Clock,
    case_id: CaseId,
    *,
    language: str,
    to: str,
    subject: str,
    body: str,
    key: str,
    by: str,
) -> tuple[CustomerMessage, bool]:
    """(message, new). `new` is False for a repeat: the same key, a message of this case that is on its way, or the very
    same message that was sent before. The caller sends only a new one."""
    now = clock.now()
    with db.transaction(conn):
        _check_role(conn, by)
        case = cases.get_case(conn, case_id)
        if case is None:
            raise LookupError("no such case")
        same = (language, to, subject, body)
        for old in repo.list_for_case(conn, case_id):
            is_same = (old.language, old.to_address, old.subject, old.body) == same
            if old.idempotency_key == key:
                if not is_same:
                    raise KeyReusedError("this key was used for another message")
                return old, False
            if old.status == "SENDING" and not is_stale(old, now):
                return old, False
            if is_same and old.status == "SENT" and old.run_no == case.current_run_no:
                return old, False
        kind = KIND.get(case.status)
        if kind is None:
            raise NothingToTellError(case.status.value)
        if repo.get_email(conn, case_id) != to:
            raise AddressChangedError("the address is not the stored one")
        message = CustomerMessage(
            message_id=f"MSG-{uuid.uuid4().hex[:12].upper()}",
            case_id=case_id,
            run_no=case.current_run_no,
            kind=kind,
            language=language,
            to_address=to,
            subject=subject,
            body=body,
            status="SENDING",
            problem=None,
            idempotency_key=key,
            sent_by=by,
            created_at=now.isoformat(),
            finished_at=None,
        )
        repo.insert(conn, message)
    return message, True


def finish(
    conn: sqlite3.Connection,
    clock: Clock,
    message: CustomerMessage,
    status: Status,
    problem: str | None,
    *,
    request_id: str,
) -> None:
    """Close a message once. A sent one is recorded in the audit trail in the same transaction."""
    at = clock.now()
    with db.transaction(conn):
        if not repo.close(conn, message.message_id, status, problem, at.isoformat()):
            return
        if status == "SENT":
            audit_chain.append_event(
                conn,
                action=AuditAction.CUSTOMER_MESSAGE_SENT,
                actor_kind=ActorKind.USER,
                actor_user_id=message.sent_by,
                case_id=message.case_id,
                run_no=message.run_no,
                subject_ref=message.message_id,
                request_id=request_id,
                at=at,
            )


__all__ = [
    "KIND",
    "AddressChangedError",
    "KeyReusedError",
    "MayNotSendError",
    "NothingToTellError",
    "begin",
    "finish",
    "is_stale",
    "set_email",
]
