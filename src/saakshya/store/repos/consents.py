"""The `case_consents` table: a record of the applicant's consent. Row access only; rows are only added.

Owner: Hansika. Allowed imports: contracts, stdlib only.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Final, Literal

Basis = Literal["SIGNED_FORM", "ELECTRONIC", "ON_A_CALL"]
BASES: Final[tuple[Basis, ...]] = ("SIGNED_FORM", "ELECTRONIC", "ON_A_CALL")


@dataclass(frozen=True)
class Consent:
    consent_id: str
    case_id: str
    basis: Basis
    purpose: str
    notice_version: str
    recorded_by: str
    recorded_at: str


def insert(conn: sqlite3.Connection, consent: Consent) -> None:
    conn.execute(
        "INSERT INTO case_consents (consent_id, case_id, basis, purpose, notice_version, recorded_by, recorded_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            consent.consent_id,
            consent.case_id,
            consent.basis,
            consent.purpose,
            consent.notice_version,
            consent.recorded_by,
            consent.recorded_at,
        ),
    )


def list_for_case(conn: sqlite3.Connection, case_id: str) -> list[Consent]:
    """Oldest first, the order they were recorded in."""
    rows = conn.execute(
        "SELECT consent_id, case_id, basis, purpose, notice_version, recorded_by, recorded_at FROM case_consents "
        "WHERE case_id = ? ORDER BY recorded_at, consent_id",
        (case_id,),
    ).fetchall()
    return [
        Consent(
            consent_id=str(r["consent_id"]),
            case_id=str(r["case_id"]),
            basis=r["basis"],
            purpose=str(r["purpose"]),
            notice_version=str(r["notice_version"]),
            recorded_by=str(r["recorded_by"]),
            recorded_at=str(r["recorded_at"]),
        )
        for r in rows
    ]
