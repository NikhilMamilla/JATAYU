"""The `parsed_docs` repository: GstReturn, ItrReturn, FinancialStatements, KycPack, UdyamRecord,
BureauReport, and LoanApplication, one generic table keyed by `doc_type`, with a small typed
wrapper per model so callers (and mypy) see the real type back, not a union.

Owner: Nikhil. Allowed imports: contracts, stdlib only.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from saakshya.contracts.ids import CaseId
from saakshya.contracts.parsed import (
    BureauReport,
    FinancialStatements,
    GstReturn,
    ItrReturn,
    KycPack,
    LoanApplication,
    UdyamRecord,
)
from saakshya.store.repos._blobstore import insert_blob

ParsedDocType = Literal[
    "GST_RETURN", "ITR", "FINANCIAL_STATEMENTS", "KYC", "UDYAM", "BUREAU_REPORT", "LOAN_APPLICATION"
]


def _insert(
    conn: sqlite3.Connection,
    case_id: CaseId,
    run_no: int,
    doc_type: ParsedDocType,
    payload_json: str,
    *,
    at: datetime,
) -> str:
    """Always inserts a new row (these models carry no natural id of their own) and returns the
    generated `parsed_id`. Must run inside the caller's transaction."""
    parsed_id = str(uuid.uuid4())
    insert_blob(
        conn,
        "parsed_docs",
        "parsed_id",
        parsed_id,
        extra_columns={"case_id": case_id, "run_no": run_no, "doc_type": doc_type},
        payload_json=payload_json,
        created_at=at.isoformat(),
    )
    return parsed_id


def _list(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int, doc_type: ParsedDocType
) -> list[str]:
    """Rows written without a content hash (fixtures, rows from before migration 0006) are all returned, in
    insertion order, exactly as before. Rows the ingestion writer wrote carry a hash; a re-parse with other
    values leaves two of them, and the reader takes the LATEST per case, run and document type (design note
    MIGRATION_0006_NOTE.md, section 5, item 1; limit: it cannot tell a re-parse from a sibling document of the
    same type, so it needs the `doc_id` CCR before a parser writes several rows of one type)."""
    rows = conn.execute(
        "SELECT payload_json, payload_sha256 FROM parsed_docs "
        "WHERE case_id = ? AND run_no = ? AND doc_type = ? ORDER BY created_at, rowid",
        (case_id, run_no, doc_type),
    ).fetchall()
    plain = [r["payload_json"] for r in rows if r["payload_sha256"] is None]
    hashed = [r["payload_json"] for r in rows if r["payload_sha256"] is not None]
    return plain + hashed[-1:]


_DOC_TYPE_OF: dict[type[BaseModel], ParsedDocType] = {
    GstReturn: "GST_RETURN",
    ItrReturn: "ITR",
    FinancialStatements: "FINANCIAL_STATEMENTS",
    KycPack: "KYC",
    UdyamRecord: "UDYAM",
    BureauReport: "BUREAU_REPORT",
    LoanApplication: "LOAN_APPLICATION",
}


def insert_hashed(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int, doc: BaseModel, *, at: datetime
) -> bool:
    """The ingestion writer's insert, idempotent on `(case_id, run_no, doc_type, payload_sha256)`: the same
    parsed document twice in one run is one row; the same one in another run is its own row; a changed
    re-parse adds a row (first write is never replaced). Returns True if a row was inserted."""
    doc_type = _DOC_TYPE_OF[type(doc)]
    canonical = json.dumps(doc.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    parsed_id = "PRS-" + hashlib.sha256(f"{run_no}:{doc_type}:{digest}".encode()).hexdigest()[:32]
    return insert_blob(
        conn,
        "parsed_docs",
        "parsed_id",
        parsed_id,
        extra_columns={
            "case_id": case_id,
            "run_no": run_no,
            "doc_type": doc_type,
            "payload_sha256": digest,
        },
        payload_json=doc.model_dump_json(),
        created_at=at.isoformat(),
    )


def insert_gst_return(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int, doc: GstReturn, *, at: datetime
) -> str:
    return _insert(conn, case_id, run_no, "GST_RETURN", doc.model_dump_json(), at=at)


def list_gst_returns(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int
) -> tuple[GstReturn, ...]:
    return tuple(
        GstReturn.model_validate_json(p) for p in _list(conn, case_id, run_no, "GST_RETURN")
    )


def insert_itr_return(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int, doc: ItrReturn, *, at: datetime
) -> str:
    return _insert(conn, case_id, run_no, "ITR", doc.model_dump_json(), at=at)


def list_itr_returns(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int
) -> tuple[ItrReturn, ...]:
    return tuple(ItrReturn.model_validate_json(p) for p in _list(conn, case_id, run_no, "ITR"))


def insert_financial_statements(
    conn: sqlite3.Connection,
    case_id: CaseId,
    run_no: int,
    doc: FinancialStatements,
    *,
    at: datetime,
) -> str:
    return _insert(conn, case_id, run_no, "FINANCIAL_STATEMENTS", doc.model_dump_json(), at=at)


def list_financial_statements(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int
) -> tuple[FinancialStatements, ...]:
    return tuple(
        FinancialStatements.model_validate_json(p)
        for p in _list(conn, case_id, run_no, "FINANCIAL_STATEMENTS")
    )


def insert_kyc_pack(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int, doc: KycPack, *, at: datetime
) -> str:
    return _insert(conn, case_id, run_no, "KYC", doc.model_dump_json(), at=at)


def list_kyc_packs(conn: sqlite3.Connection, case_id: CaseId, run_no: int) -> tuple[KycPack, ...]:
    return tuple(KycPack.model_validate_json(p) for p in _list(conn, case_id, run_no, "KYC"))


def insert_udyam_record(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int, doc: UdyamRecord, *, at: datetime
) -> str:
    return _insert(conn, case_id, run_no, "UDYAM", doc.model_dump_json(), at=at)


def list_udyam_records(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int
) -> tuple[UdyamRecord, ...]:
    return tuple(UdyamRecord.model_validate_json(p) for p in _list(conn, case_id, run_no, "UDYAM"))


def insert_bureau_report(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int, doc: BureauReport, *, at: datetime
) -> str:
    return _insert(conn, case_id, run_no, "BUREAU_REPORT", doc.model_dump_json(), at=at)


def list_bureau_reports(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int
) -> tuple[BureauReport, ...]:
    return tuple(
        BureauReport.model_validate_json(p) for p in _list(conn, case_id, run_no, "BUREAU_REPORT")
    )


def insert_loan_application(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int, doc: LoanApplication, *, at: datetime
) -> str:
    return _insert(conn, case_id, run_no, "LOAN_APPLICATION", doc.model_dump_json(), at=at)


def list_loan_applications(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int
) -> tuple[LoanApplication, ...]:
    return tuple(
        LoanApplication.model_validate_json(p)
        for p in _list(conn, case_id, run_no, "LOAN_APPLICATION")
    )
