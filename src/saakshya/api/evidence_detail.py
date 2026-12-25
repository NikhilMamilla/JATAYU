"""What an evidence id points at, in words the officer can read: for a bank row the stored transaction's date,
party, amount and direction; for any other paper its type and the parsed field that cites the id. Owner: Rishith.

Read only. Every read is scoped by the case and by the run that recorded the evidence, so nothing here can reach
another case's rows. Document text (the party) is returned as untrusted data and never logged.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Literal

from pydantic import BaseModel

from saakshya.contracts.enums import DocType
from saakshya.contracts.evidence import Evidence
from saakshya.store.repos import bank_statements, parsed_docs
from saakshya.store.repos import documents as documents_repo


@dataclass(frozen=True)
class EvidenceDetail:
    doc_type: DocType | None = None
    field_name: str | None = None
    txn_date: date | None = None
    party: str | None = None
    amount_paise: int | None = None
    direction: Literal["CR", "DR"] | None = None


def describe(conn: sqlite3.Connection, row: Evidence) -> EvidenceDetail:
    """The readable detail of one evidence row of `row.case_id`. Empty fields when nothing stored matches."""
    doc_type = _doc_type(conn, row.case_id, row.doc_id)
    statements = bank_statements.list_bank_statements(conn, row.case_id, row.created_run_no)
    if row.kind == "T":
        for statement in statements:
            for txn in statement.transactions:
                if txn.ev_id == row.ev_id:
                    return EvidenceDetail(
                        doc_type=doc_type,
                        txn_date=txn.txn_date,
                        party=txn.counterparty_raw,
                        amount_paise=txn.amount_paise,
                        direction=txn.direction,
                    )
        return EvidenceDetail(doc_type=doc_type)
    return EvidenceDetail(
        doc_type=doc_type, field_name=_field_name(conn, row, doc_type, statements)
    )


def _doc_type(conn: sqlite3.Connection, case_id: str, doc_id: str) -> DocType | None:
    for doc in documents_repo.list_documents(conn, case_id):
        if doc.doc_id == doc_id:
            return doc.doc_type
    return None


def _field_name(
    conn: sqlite3.Connection,
    row: Evidence,
    doc_type: DocType | None,
    statements: Iterable[BaseModel],
) -> str | None:
    case_id, run_no = row.case_id, row.created_run_no
    papers: list[BaseModel] = list(statements)
    if doc_type in (None, DocType.KYC):
        papers.extend(parsed_docs.list_kyc_packs(conn, case_id, run_no))
    if doc_type in (None, DocType.UDYAM):
        papers.extend(parsed_docs.list_udyam_records(conn, case_id, run_no))
    if doc_type in (None, DocType.BUREAU_REPORT):
        papers.extend(parsed_docs.list_bureau_reports(conn, case_id, run_no))
    if doc_type in (None, DocType.FINANCIAL_STATEMENTS):
        papers.extend(parsed_docs.list_financial_statements(conn, case_id, run_no))
    if doc_type in (None, DocType.LOAN_APPLICATION):
        papers.extend(parsed_docs.list_loan_applications(conn, case_id, run_no))
    if doc_type in (None, DocType.GST_RETURN_1, DocType.GST_RETURN_3B):
        papers.extend(parsed_docs.list_gst_returns(conn, case_id, run_no))
    if doc_type in (None, DocType.ITR):
        papers.extend(parsed_docs.list_itr_returns(conn, case_id, run_no))
    for paper in papers:
        field_ev_ids: Mapping[str, str] = getattr(paper, "field_ev_ids", {})
        for name, ev_id in field_ev_ids.items():
            if ev_id == row.ev_id:
                return name
        for person in getattr(paper, "related_persons", ()):
            if person.ev_id == row.ev_id:
                return "related_persons"
    return None
