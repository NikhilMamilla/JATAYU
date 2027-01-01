"""The `evidence` repository, and the `EvidenceResolver` port implementation.

Owner: Nikhil. Allowed imports: contracts, `store.write_errors`, stdlib only.
"""

from __future__ import annotations

import sqlite3

from saakshya.contracts.enums import ExtractionSource
from saakshya.contracts.evidence import Evidence, EvidenceKind
from saakshya.contracts.ids import CaseId, EvidenceId
from saakshya.store.write_errors import ConflictingWriteError

_MAY_DIFFER = {
    "created_run_no",
    "schema_version",
}  # a re-run has its own number; the version is not saved


def insert_evidence(conn: sqlite3.Connection, evidence: Evidence) -> bool:
    """`INSERT OR IGNORE` semantics (master.md 8.2): idempotent on `(case_id, ev_id)`, so the
    same content-hash-derived `ev_id` in two different cases is not dropped. Returns `True` if
    a new row was inserted, `False` if the same row is already there (a re-run: only `created_run_no`
    differs, and the first one stays). Raises `ConflictingWriteError` if the saved row says something
    else. Must run inside the caller's transaction."""
    cursor = conn.execute(
        "INSERT OR IGNORE INTO evidence "
        "(ev_id, case_id, doc_id, page, row, kind, extraction_source, confidence_pct, "
        "text_excerpt, created_run_no) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            evidence.ev_id,
            evidence.case_id,
            evidence.doc_id,
            evidence.page,
            evidence.row,
            evidence.kind,
            evidence.extraction_source.value,
            evidence.confidence_pct,
            evidence.text_excerpt,
            evidence.created_run_no,
        ),
    )
    if cursor.rowcount > 0:
        return True
    saved = get_evidence(conn, evidence.ev_id, evidence.case_id)
    if saved is None or saved.model_dump(exclude=_MAY_DIFFER) != evidence.model_dump(
        exclude=_MAY_DIFFER
    ):
        raise ConflictingWriteError(
            "evidence with this id is already saved with other content",
            case_id=evidence.case_id,
            run_no=evidence.created_run_no,
            table="evidence",
            key=evidence.ev_id,
        )
    return False


def get_evidence(conn: sqlite3.Connection, ev_id: EvidenceId, case_id: CaseId) -> Evidence | None:
    row = conn.execute(
        "SELECT * FROM evidence WHERE ev_id = ? AND case_id = ?", (ev_id, case_id)
    ).fetchone()
    if row is None:
        return None
    kind: EvidenceKind = row["kind"]
    return Evidence(
        ev_id=row["ev_id"],
        case_id=row["case_id"],
        doc_id=row["doc_id"],
        page=row["page"],
        row=row["row"],
        kind=kind,
        extraction_source=ExtractionSource(row["extraction_source"]),
        confidence_pct=row["confidence_pct"],
        text_excerpt=row["text_excerpt"],
        created_run_no=row["created_run_no"],
    )


def evidence_exists(conn: sqlite3.Connection, ev_id: EvidenceId, case_id: CaseId) -> bool:
    row = conn.execute(
        "SELECT 1 FROM evidence WHERE ev_id = ? AND case_id = ?", (ev_id, case_id)
    ).fetchone()
    return row is not None


class StoreEvidenceResolver:
    """The store's implementation of `contracts.ports.EvidenceResolver`, bound to one
    connection. `get()` raises `KeyError` for an unknown id (the protocol gives no other way to
    signal absence; `exists()` is the non-raising check)."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def exists(self, ev_id: EvidenceId, case_id: CaseId) -> bool:
        return evidence_exists(self._conn, ev_id, case_id)

    def get(self, ev_id: EvidenceId, case_id: CaseId) -> Evidence:
        evidence = get_evidence(self._conn, ev_id, case_id)
        if evidence is None:
            raise KeyError(f"no evidence {ev_id!r} in case {case_id!r}")
        return evidence
