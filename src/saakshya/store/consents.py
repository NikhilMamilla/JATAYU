"""A record of the applicant's consent: who may add one, and that it is never changed.

Owner: Hansika. Allowed imports: contracts, stdlib only.

It records; it does not block analysis, and nothing reads it to decide anything. A record is added in one transaction
with the check that the case exists and that an officer or admin adds it. A wrong record is corrected by adding a new
one: the table refuses a change or a deletion (migration 0013). No audit action of its own.
"""

from __future__ import annotations

import sqlite3
import uuid

from saakshya.contracts.enums import Role
from saakshya.contracts.ids import CaseId
from saakshya.contracts.ports import Clock
from saakshya.store import db
from saakshya.store.repos import cases, users
from saakshya.store.repos.consents import Basis, Consent, insert


class MayNotRecordError(ValueError):
    """Only an officer or admin records consent."""


def record(
    conn: sqlite3.Connection,
    clock: Clock,
    case_id: CaseId,
    *,
    basis: Basis,
    purpose: str,
    notice_version: str,
    by: str,
) -> Consent:
    with db.transaction(conn):
        user = users.get_by_id(conn, by)
        if user is None or user.role not in (Role.OFFICER, Role.ADMIN):
            raise MayNotRecordError("this role may not record consent")
        if cases.get_case(conn, case_id) is None:
            raise LookupError("no such case")
        consent = Consent(
            consent_id=f"CNS-{uuid.uuid4().hex[:12].upper()}",
            case_id=case_id,
            basis=basis,
            purpose=purpose,
            notice_version=notice_version,
            recorded_by=by,
            recorded_at=clock.now().isoformat(),
        )
        insert(conn, consent)
    return consent
