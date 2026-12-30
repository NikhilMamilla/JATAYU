"""The log of one run for the "Behind the screen" page: who wrote what, and at which millisecond.

Rows of the same kind that one agent wrote in a row become one line ("80 figures"), so the log can be read; findings,
objections and messages stay one by one. Nothing is timed or invented here: every time is the time a row was stored.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from itertools import groupby

from pydantic import Field

from saakshya.agents.cam_writer.words import FINDINGS, OBJECTIONS
from saakshya.api.schemas import ApiModel, UntrustedText
from saakshya.contracts.case import CaseRecord
from saakshya.store.repos import activity, documents, messages

ONE_BY_ONE = frozenset({"DOCUMENT", "MESSAGE"})
BY_CODE = frozenset({"FINDING", "OBJECTION"})
MORE_WORDS = {
    "EXTRACTION_FAILED": "a part of a file that could not be read or checked",
    "BALANCE_BREAK": "a balance that does not add up",
    "POLICY_HARD_FAIL": "a hard rule that did not pass",
    "POLICY_SOFT_FAIL": "a soft rule that did not pass",
    "KYC_IDENTITY_MISMATCH": "a paper with another name or PAN",
    "HIDDEN_TEXT": "text that a reader can't see",
    "ACTIVE_CONTENT": "a file with a script or another file inside it",
    "BUREAU_MISSING_THIN_FILE": "no credit history to look at",
    "BUREAU_STALE": "a credit bureau report that is too old",
    "DOC_DUPLICATE": "the same paper twice",
    "DOC_MISSING": "a paper that is missing",
    "DOC_TYPE_UNCERTAIN": "a file whose kind is not sure",
    "FS_MISMATCH": "financial statements that do not match the other papers",
    "GST_1_3B_MISMATCH": "two GST returns that do not match",
    "INJECTION_PHRASE": "a sentence that tries to give the system an order",
    "ITR_MISMATCH": "an income tax return that does not match the other papers",
    "KYC_IDENTITY_POSSIBLE": "a name that is close but not the same",
    "LOW_OCR_CONFIDENCE": "text that could not be read with certainty",
    "NO_FEASIBLE_STRUCTURE": "no loan amount that fits every limit",
    "PAGE_SEQUENCE": "pages that are missing or in the wrong order",
    "PERIOD_GAP": "a period that no paper covers",
    "POLICY_UNKNOWN_FACT": "a rule that could not be checked, because a fact is missing",
    "RISK_INCONCLUSIVE": "too few facts for a risk grade",
    "TAMPER_METADATA": "signs that the file was changed",
    "UDYAM_INVALID": "a Udyam registration that is not valid",
    "UNIT_SUSPECT": "an amount that may be in lakh instead of rupees",
}

MORE_OBJECTIONS = {"AGENT_FAILED": "an agent that did not finish"}


class ActivityLineView(ApiModel):
    after_ms: int
    agent: str
    kind: str
    count: int
    text: UntrustedText
    to: str | None = None
    codes: list[str] = Field(
        default_factory=list,
        description="What the rows of this line are, each once: metric, rule, finding or objection codes, document ids",
    )


class ActivityView(ApiModel):
    run_no: int | None
    status: str
    total_ms: int | None
    lines: list[ActivityLineView]


def _one(text: str) -> str:
    return text[:1].upper() + text[1:]


def activity_view(conn: sqlite3.Connection, record: CaseRecord) -> ActivityView:
    run_no = record.current_run_no
    if run_no is None:
        return ActivityView(run_no=None, status=record.status, total_ms=None, lines=[])
    rows = activity.list_written(conn, record.case_id, run_no)
    started, finished = activity.run_times(conn, record.case_id, run_no)
    zero = datetime.fromisoformat(started) if started else None

    def ms(at: str) -> int:
        return (
            0
            if zero is None
            else max(0, round((datetime.fromisoformat(at) - zero).total_seconds() * 1000))
        )

    kinds = {d.doc_id: str(d.doc_type) for d in documents.list_documents(conn, record.case_id)}
    said = iter(messages.list_messages(conn, record.case_id, run_no))
    lines: list[ActivityLineView] = []
    key = 0

    def group(row: activity.Written) -> tuple[str, str, str]:
        nonlocal key
        key += row.kind in ONE_BY_ONE
        same = str(key) if row.kind in ONE_BY_ONE else row.code if row.kind in BY_CODE else ""
        return row.agent, row.kind, same

    for (agent, kind, _), items in groupby(rows, key=group):
        found = list(items)
        first, to = found[0], None
        if kind == "DOCUMENT":
            text = kinds.get(first.code, "")
        elif kind == "FINDING":
            text = f"{_one(FINDINGS.get(first.code) or MORE_WORDS.get(first.code, first.code))} ({first.other.lower()})"
        elif kind == "OBJECTION":
            text = _one(OBJECTIONS.get(first.code) or MORE_OBJECTIONS.get(first.code, first.code))
        elif kind == "MESSAGE":
            message = next(said, None)
            text, to = ("" if message is None else message.text), first.other
        else:
            text = ""
        lines.append(
            ActivityLineView(
                after_ms=ms(first.at),
                agent=agent,
                kind=kind,
                count=len(found),
                text=text,
                to=to,
                codes=list(dict.fromkeys(row.code for row in found)),
            )
        )
    return ActivityView(
        run_no=run_no,
        status=record.status,
        total_ms=ms(finished) if finished else None,
        lines=lines,
    )
