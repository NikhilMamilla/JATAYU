"""The same company in two cases: a party of a money circle in one case that also pays or is paid in another.

Only parties of a CIRCULAR_TRADING finding are followed. Two honest businesses can share a supplier, so an ordinary
shared name is not shown. A shared name is a reason to look, not a finding: it changes no grade and blocks nothing."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from typing import Final

from pydantic import Field

from saakshya.api.schemas import ApiModel, Paise, ReviewPacket, UntrustedText
from saakshya.contracts.parsed import BankStatement
from saakshya.kernel.recon.parties import canonical_party_name
from saakshya.store.repos import bank_statements

MAX_LINKS: Final = 10
MAX_ROWS: Final = 20


class LinkView(ApiModel):
    party: UntrustedText
    other_case_id: str
    other_name: UntrustedText
    also_circle_here: bool = Field(description="The party is in a money circle of this case too")
    payments: int = Field(ge=0)
    paise: Paise = Field(description="All payments with this party in this case, both ways")
    ev_ids: list[str]


def _circle(packet: ReviewPacket | None) -> dict[str, str]:
    """Canonical name -> the name as printed, for everybody in a money circle of the case."""
    out: dict[str, str] = {}
    for f in packet.findings if packet else []:
        for p in f.money_circle.parties if f.money_circle else []:
            if key := canonical_party_name(p.label):
                out.setdefault(key, p.label)
    return out


def _payments(statements: Sequence[BankStatement], key: str) -> tuple[int, int, list[str]]:
    rows = [
        t
        for s in statements
        if s.holder_role == "APPLICANT"
        for t in s.transactions
        if t.counterparty_raw and canonical_party_name(t.counterparty_raw) == key
    ]
    return len(rows), sum(t.amount_paise for t in rows), [t.ev_id for t in rows[:MAX_ROWS]]


def links_view(
    conn: sqlite3.Connection,
    case_id: str,
    run_no: int | None,
    others: Sequence[tuple[str, str, ReviewPacket | None]],
    mine: ReviewPacket | None,
) -> list[LinkView]:
    """`others`: (case id, name, packet) of every other case."""
    if run_no is None:
        return []
    statements = bank_statements.list_bank_statements(conn, case_id, run_no)
    here = _circle(mine)
    own = {
        canonical_party_name(s.holder_name)
        for s in statements
        if s.holder_role == "APPLICANT" and s.holder_name
    }
    out: list[LinkView] = []
    for other_id, name, packet in others:
        for key, label in _circle(packet).items():
            if key in own:
                continue
            count, paise, ev_ids = _payments(statements, key)
            if not count and key not in here:
                continue
            out.append(
                LinkView(
                    party=label,
                    other_case_id=other_id,
                    other_name=name,
                    also_circle_here=key in here,
                    payments=count,
                    paise=paise,
                    ev_ids=ev_ids,
                )
            )
    out.sort(key=lambda x: (not x.also_circle_here, -x.paise, x.other_case_id))
    return out[:MAX_LINKS]
