"""T-ORC: two cases that share one file (same content, same content-hash-derived `ev_id`) do
not mix evidence when run through the real graph — each case's `CaseReader` sees only its own
case's rows (W1-09 brief; the underlying store fix is `fix(store)` commit `a2b4513`)."""

from __future__ import annotations

import sqlite3

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.enums import CaseStatus
from saakshya.orchestrator import graph
from saakshya.store import lifecycle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit


def test_two_cases_sharing_one_file_each_run_independently(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    bundle, _label = build_scenario_a(1)
    shared_ev_ids = bundle.all_evidence_ids()
    assert shared_ev_ids

    case_a = seed_case_from_bundle(conn, clock, bundle, case_id="CASE-SHARED-A")
    case_b = seed_case_from_bundle(conn, clock, bundle, case_id="CASE-SHARED-B")
    assert case_a != case_b

    # The same file (same content-hash-derived ev_id) resolves in both cases.
    resolver = StoreEvidenceResolver(conn)
    for ev_id in shared_ev_ids:
        assert resolver.exists(ev_id, case_a)
        assert resolver.exists(ev_id, case_b)

    reader_a = StoreCaseReader(conn, case_id=case_a, run_no=1)
    reader_b = StoreCaseReader(conn, case_id=case_b, run_no=1)
    assert len(reader_a.documents()) == len(reader_b.documents()) == len(bundle.documents)

    lifecycle.start_run(conn, clock, case_a, request_id="req-a")
    lifecycle.start_run(conn, clock, case_b, request_id="req-b")

    state_a = graph.run_once(
        conn, clock, case_id=case_a, run_no=1, run_id="RUN-shared-a-0001", correlation_id="corr-a"
    )
    state_b = graph.run_once(
        conn, clock, case_id=case_b, run_no=1, run_id="RUN-shared-b-0001", correlation_id="corr-b"
    )
    assert state_a.status == CaseStatus.AWAITING_APPROVAL
    assert state_b.status == CaseStatus.AWAITING_APPROVAL

    # Each case's own audit trail is its own: case A's events never mention case B's id.
    events_a = lifecycle.list_audit(conn, case_a)
    events_b = lifecycle.list_audit(conn, case_b)
    assert all(e.case_id in (case_a, None) for e in events_a)
    assert all(e.case_id in (case_b, None) for e in events_b)
