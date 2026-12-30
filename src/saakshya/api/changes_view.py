"""What changed since the run before: two stored runs of one case, put through `assistant.changes`. Only reads."""

from __future__ import annotations

import json
import re
import sqlite3
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from pydantic import Field

from saakshya.api.schemas import ApiModel, UntrustedText
from saakshya.assistant.changes import Changes, Result, Row, Run, State, Statement, compare
from saakshya.assistant.subjects import INDIA
from saakshya.store import lifecycle
from saakshya.store.repos import bank_statements, cases, documents, users
from saakshya.store.repos import decisions as decisions_repo

_DOC = re.compile(r"\bev:([0-9A-F]{6}):")
_DONE = {"SEND_BACK": "Sent back", "REJECT": "Rejected", "APPROVE": "Approved"}


class DifferenceView(ApiModel):
    state: State
    name: str
    before: UntrustedText
    now: UntrustedText


class ChangesView(ApiModel):
    compared: list[int] | None = Field(description="The two run numbers; null: fewer than two runs have a result")  # fmt: skip
    result: Result
    headline: str
    detail: UntrustedText
    decision: UntrustedText | None = Field(description="The decision that led to the second run")
    note: str | None = Field(description="Which run was left out")
    rows: list[DifferenceView] = Field(description="Only what differs, or is still a problem")


NOTHING_TO_COMPARE = ChangesView(compared=None, result="NONE", headline="", detail="", decision=None, note=None, rows=[])  # fmt: skip


def _papers(conn: sqlite3.Connection, case_id: str, run_no: int) -> dict[str, frozenset[str]]:
    """The files that this run read. A file that was set aside, such as the old statement, is not among them."""
    read: set[str] = set()
    for table in ("bank_statements", "parsed_docs"):
        for (payload,) in conn.execute(f"SELECT payload_json FROM {table} WHERE case_id = ? AND run_no = ?", (case_id, run_no)):  # noqa: S608 - two fixed names  # fmt: skip
            read.update(_DOC.findall(json.dumps(json.loads(payload).get("field_ev_ids") or payload)))  # fmt: skip
    papers: dict[str, set[str]] = defaultdict(set)
    for d in documents.list_documents(conn, case_id):
        if (short := d.sha256[:6].upper()) in read:
            papers[d.doc_type.value].add(short)
    return {k: frozenset(v) for k, v in papers.items()}


def _run(conn: sqlite3.Connection, case_id: str, run_no: int, view: Callable[[Any], Any]) -> Run | None:  # fmt: skip
    packet = lifecycle.get_review_packet(conn, case_id, run_no)
    row = cases.get_run(conn, case_id, run_no)
    if packet is None or row is None or row.status != "SUCCEEDED":
        return None
    statements = bank_statements.list_bank_statements(conn, case_id, run_no)
    risk = packet.risk_assessment
    return Run(
        run_no,
        view(packet).model_dump(mode="json"),
        None if risk is None else (risk.score_points, risk.max_points),
        _papers(conn, case_id, run_no),
        [Statement(s.account_holder_key, s.period_start, s.period_end) for s in statements],
        {
            t.ev_id: Row(t.account_holder_key, t.txn_date, t.counterparty_raw or "", t.amount_paise, str(t.direction))
            for s in statements
            for t in s.transactions
        },
    )  # fmt: skip


def _decision(conn: sqlite3.Connection, case_id: str, run_no: int) -> str | None:
    d = decisions_repo.get_for_run(conn, case_id, run_no)
    if d is None:
        return None
    user, day = users.get_by_id(conn, d.decided_by), d.decided_at.astimezone(INDIA)
    who = f" by {user.username}" if user else ""
    reason = f": {d.reason_text}" if d.reason_text else "."
    return f"{_DONE[d.kind.value]}{who} on {day.day} {day:%B %Y}{reason}"


def changes_view(conn: sqlite3.Connection, case_id: str, view: Callable[[Any], Any]) -> ChangesView | None:  # fmt: skip
    """The last two runs that have a result. `view` turns a stored packet into the one the case page shows."""
    if cases.get_case(conn, case_id) is None:
        return None
    done: list[Run] = []
    left_out: list[int] = []
    for run_no in range(cases.latest_run_no(conn, case_id) or 0, 0, -1):
        if (run := _run(conn, case_id, run_no, view)) is None:
            left_out.append(run_no)
        else:
            done.append(run)
        if len(done) == 2:
            break
    if len(done) < 2:
        return NOTHING_TO_COMPARE
    new, old = done
    found: Changes = compare(old, new)
    runs = " and ".join(str(n) for n in sorted(left_out))
    note = f"Run{'s' if len(left_out) > 1 else ''} {runs} {'have' if len(left_out) > 1 else 'has'} no result, so {'they are' if len(left_out) > 1 else 'it is'} left out."  # fmt: skip
    return ChangesView(
        compared=[old.run_no, new.run_no],
        result=found.result,
        headline=found.headline,
        detail=found.detail,
        decision=_decision(conn, case_id, old.run_no),
        note=note if left_out else None,
        rows=[DifferenceView(state=r.state, name=r.name, before=r.before, now=r.now) for r in found.rows],
    )  # fmt: skip


__all__ = ["NOTHING_TO_COMPARE", "ChangesView", "changes_view"]
