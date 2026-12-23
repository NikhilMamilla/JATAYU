"""Shared fixtures for tests/orchestrator/."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from synthetic.generator.bundle import CaseBundle

from saakshya.contracts.ids import CaseId
from saakshya.store import db
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import bank_statements, cases, documents, evidence, parsed_docs


class FakeClock:
    """A `contracts.ports.Clock` double with a controllable, monotonically-advancing time."""

    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 12, 2, 20, 0, 0, tzinfo=UTC)

    def now(self) -> datetime:
        value = self._now
        self._now = self._now + timedelta(seconds=1)
        return value

    def advance(self, seconds: int) -> None:
        self._now = self._now + timedelta(seconds=seconds)


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def seed_case_from_bundle(
    conn: sqlite3.Connection,
    clock: FakeClock,
    bundle: CaseBundle,
    *,
    case_id: CaseId | None = None,
    run_no: int = 1,
    applicant_name: str | None = None,
) -> CaseId:
    """Load a synthetic `CaseBundle`'s documents/evidence/bank-statements/parsed-docs into the
    real store, under `case_id` (default: the bundle's own). This is test-only ingestion
    infrastructure, standing in for Hansika's upload/ingestion service, which does not exist
    yet — never imported by `src/`.

    When `case_id` overrides the bundle's own (loading the same synthetic bundle twice under
    two different cases, to exercise cross-case isolation), each `doc_id` is also remapped by
    prefixing it with `case_id`: `documents.doc_id` is a single-column primary key (unlike
    `evidence`/`bank_statements`/`parsed_docs`, store fix `a2b4513`), so two cases loading the
    literally same `doc_id` would collide via `INSERT OR IGNORE` — not a realistic scenario
    (real uploads mint a fresh `doc_id` per upload event even for identical file content), and
    out of scope to fix in the store here. `sha256` (so `ev_id`) is left untouched, which is
    what "the same file" actually means.

    `applicant_name` is the name shown on the case (the demo seed gives each case a business name); the default is
    `Synthetic <scenario id>` as before. It changes the case record only, nothing the agents read."""
    target_case_id: CaseId = case_id or bundle.case_id
    remap_doc_ids = case_id is not None and case_id != bundle.case_id
    with db.transaction(conn):
        cases.insert_case(
            conn,
            case_id=target_case_id,
            applicant_name=applicant_name or f"Synthetic {bundle.scenario_id}",
            created_by="synthetic",
            synthetic=True,
            at=clock.now(),
        )
        for doc in bundle.documents:
            new_doc_id = f"{target_case_id}-{doc.doc_id}" if remap_doc_ids else doc.doc_id
            documents.insert_document(
                conn,
                doc.model_copy(update={"case_id": target_case_id, "doc_id": new_doc_id}),
                at=clock.now(),
            )
        for ev in bundle.evidence:
            new_doc_id = f"{target_case_id}-{ev.doc_id}" if remap_doc_ids else ev.doc_id
            evidence.insert_evidence(
                conn, ev.model_copy(update={"case_id": target_case_id, "doc_id": new_doc_id})
            )
        for statement in bundle.bank_statements:
            bank_statements.insert_bank_statement(
                conn, target_case_id, run_no, statement, at=clock.now()
            )
        for gst in bundle.gst_returns:
            parsed_docs.insert_gst_return(conn, target_case_id, run_no, gst, at=clock.now())
        for itr in bundle.itr_returns:
            parsed_docs.insert_itr_return(conn, target_case_id, run_no, itr, at=clock.now())
        for fs in bundle.financial_statements:
            parsed_docs.insert_financial_statements(
                conn, target_case_id, run_no, fs, at=clock.now()
            )
        for kyc in bundle.kyc_packs:
            parsed_docs.insert_kyc_pack(conn, target_case_id, run_no, kyc, at=clock.now())
        for udyam in bundle.udyam_records:
            parsed_docs.insert_udyam_record(conn, target_case_id, run_no, udyam, at=clock.now())
        for bureau in bundle.bureau_reports:
            parsed_docs.insert_bureau_report(conn, target_case_id, run_no, bureau, at=clock.now())
        for loan_app in bundle.loan_applications:
            parsed_docs.insert_loan_application(
                conn, target_case_id, run_no, loan_app, at=clock.now()
            )
    return target_case_id
