"""A bank statement that was already used in another case.

Two ways to find it, both reads:

1. `SAME_FILE`: the same bytes (`documents.sha256`) filed as a bank statement in another case.
2. `SAVED_AGAIN`: the same statement saved again as a different file, so the hash is new. The last four digits of the
   account, the bank, the period and the first and last five rows all have to be equal. Narrations are left out of the
   rows: a program that saves a file again may change their spaces.

It is a warning for the officer. It changes no grade and blocks nothing. A case is named only when it is a case the
officer can open: not a removed one, and only one in `visible` (case id -> the name shown on the list), which is the
list the desk itself shows. No amount, name or text of a statement goes in a log line."""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Mapping, Sequence
from typing import Final, Literal, NamedTuple

from pydantic import Field

from saakshya.api.schemas import ApiModel, UntrustedText
from saakshya.contracts.enums import DocType
from saakshya.contracts.parsed import BankStatement
from saakshya.store.repos import bank_statements, cases

MAX_REUSE: Final = 10
EDGE_ROWS: Final = 5
MIN_ROWS: Final = 6
"""Fewer rows than this and 'the first and last five' say too little: two thin statements would look alike."""


class ReuseView(ApiModel):
    other_case_id: str
    other_name: UntrustedText
    how: Literal["SAME_FILE", "SAVED_AGAIN"] = Field(
        description="SAME_FILE: the very same file. SAVED_AGAIN: the same statement as another file"
    )
    statement_ev_id: str | None = Field(
        description="The statement of this case that matches, for the evidence link; none before it was read"
    )


class _Print(NamedTuple):
    last4: str | None
    bank: str | None
    period: tuple[str, str]
    rows: tuple[tuple[str, str, int, int | None], ...]


def _last4(masked: str | None) -> str | None:
    digits = re.sub(r"\D", "", masked or "")
    return digits[-4:] or None


def _bank(name: str | None) -> str | None:
    return " ".join(name.upper().split()) if name else None


def fingerprint(statement: BankStatement) -> _Print | None:
    """None for a statement with too few rows to tell it from another."""
    rows = sorted(statement.transactions, key=lambda t: t.seq)
    if len(rows) < MIN_ROWS:
        return None
    edge = [*rows[:EDGE_ROWS], *rows[-EDGE_ROWS:]] if len(rows) > 2 * EDGE_ROWS else rows
    return _Print(
        last4=_last4(statement.account_no_masked),
        bank=_bank(statement.bank_name),
        period=(statement.period_start.isoformat(), statement.period_end.isoformat()),
        rows=tuple(
            (t.txn_date.isoformat(), t.direction, t.amount_paise, t.balance_after_paise)
            for t in edge
        ),
    )


def _prints(statements: Sequence[BankStatement]) -> dict[_Print, str]:
    out: dict[_Print, str] = {}
    for s in statements:
        if (p := fingerprint(s)) is not None:
            out.setdefault(p, s.doc_ev_id)
    return out


def _same_file(conn: sqlite3.Connection, case_id: str) -> set[str]:
    """Live cases that hold a bank statement with the hash of one in this case."""
    rows = conn.execute(
        "SELECT DISTINCT other.case_id FROM documents mine "
        "JOIN documents other ON other.sha256 = mine.sha256 AND other.case_id <> mine.case_id "
        "JOIN cases c ON c.case_id = other.case_id AND c.removed_at IS NULL "
        "WHERE mine.case_id = ? AND mine.doc_type = ? AND other.doc_type = ?",
        (case_id, DocType.BANK_STATEMENT.value, DocType.BANK_STATEMENT.value),
    ).fetchall()
    return {str(r[0]) for r in rows}


def reuse_view(
    conn: sqlite3.Connection, case_id: str, visible: Mapping[str, str]
) -> list[ReuseView]:
    """Other cases that used this case's bank statement. `visible`: case id -> name, for cases the officer may open."""
    mine = cases.get_case(conn, case_id)
    if mine is None:
        return []
    same = _same_file(conn, case_id)
    mine_prints = (
        _prints(bank_statements.list_bank_statements(conn, case_id, mine.current_run_no))
        if mine.current_run_no is not None
        else {}
    )
    first_ev = next(iter(mine_prints.values()), None)
    out: list[ReuseView] = []
    for other_id, name in visible.items():
        if other_id == case_id:
            continue
        other = cases.get_case(conn, other_id)  # a removed case reads as None
        if other is None:
            continue
        if other_id in same:
            out.append(
                ReuseView(
                    other_case_id=other_id,
                    other_name=name,
                    how="SAME_FILE",
                    statement_ev_id=first_ev,
                )
            )
            continue
        if not mine_prints or other.current_run_no is None:
            continue
        theirs = _prints(bank_statements.list_bank_statements(conn, other_id, other.current_run_no))
        if hit := next((ev for p, ev in mine_prints.items() if p in theirs), None):
            out.append(
                ReuseView(
                    other_case_id=other_id,
                    other_name=name,
                    how="SAVED_AGAIN",
                    statement_ev_id=hit,
                )
            )
    out.sort(key=lambda x: (x.how != "SAME_FILE", x.other_case_id))
    return out[:MAX_REUSE]
