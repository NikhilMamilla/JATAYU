"""K4: what the memo points at. For every demo scenario, through the real graph: every evidence id that a memo
sentence cites can be fetched in the case it belongs to (the same read the evidence endpoint does), none belongs to
another case, and a sentence without a source is one that says something is missing. The screen counts "n of m factual
sentences point to a source" from exactly this: a sentence without any source cannot be a statement of fact."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest
from tests.cam.test_cam_agent import SCENARIOS, _run_graph
from tests.orchestrator.conftest import FakeClock

from saakshya.agents.cam_writer.claims import ClaimInputs, build_claims
from saakshya.api import evidence_detail
from saakshya.contracts.enums import FactBasis
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import evidence as evidence_repo
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


@pytest.mark.parametrize("name", SCENARIOS)
def test_k4_every_evidence_id_of_the_memo_can_be_fetched_and_belongs_to_the_case(
    conn: sqlite3.Connection, name: str
) -> None:
    case_id, _ = _run_graph(conn, FakeClock(), name)
    cam = StoreCaseReader(conn, case_id=case_id, run_no=1).cam_versions()[0]
    cited = [ev for sentence in cam.sentences for ev in sentence.ev_ids]
    assert cited, f"{name}: a memo with no source at all would make this test empty"
    for ev_id in cited:
        row = evidence_repo.get_evidence(conn, ev_id, case_id)
        assert row is not None, f"{ev_id} cannot be fetched in {case_id}"
        assert row.case_id == case_id and row.ev_id == ev_id
        evidence_detail.describe(conn, row)  # the endpoint's own reading of it does not fail


@pytest.mark.parametrize("name", SCENARIOS)
def test_k4_no_evidence_id_of_the_memo_can_be_fetched_in_another_case(
    conn: sqlite3.Connection, name: str
) -> None:
    case_id, _ = _run_graph(conn, FakeClock(), name)
    cam = StoreCaseReader(conn, case_id=case_id, run_no=1).cam_versions()[0]
    resolver = StoreEvidenceResolver(conn)
    for sentence in cam.sentences:
        for ev_id in sentence.ev_ids:
            assert resolver.exists(ev_id, case_id)
            assert not resolver.exists(ev_id, "CASE-SOMEONE-ELSE")
            assert evidence_repo.get_evidence(conn, ev_id, "CASE-SOMEONE-ELSE") is None


@pytest.mark.parametrize("name", SCENARIOS)
def test_k4_a_sentence_without_a_source_only_says_that_something_is_missing(
    conn: sqlite3.Connection, name: str
) -> None:
    """The verifier (V2) lets a sentence have no evidence only when every claim behind it has the basis MISSING."""
    case_id, _ = _run_graph(conn, FakeClock(), name)
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    claims = {
        c.claim_id: c
        for c in build_claims(
            ClaimInputs(
                case_id=case_id,
                run_no=1,
                metrics=reader.metrics(),
                findings=reader.findings(),
                policy_results=reader.policy_results(),
                objections=reader.objections(),
                risk=reader.get_risk_assessment(case_id, 1),
                applications=reader.loan_applications(),
                proposals=reader.proposals(),
                resolves=lambda ev_id: StoreEvidenceResolver(conn).exists(ev_id, case_id),
            )
        )
    }
    cam = reader.cam_versions()[0]
    without = [s for s in cam.sentences if not s.ev_ids]
    for sentence in without:
        behind = [claims[c] for c in sentence.claim_ids if c in claims]
        assert behind, f"{name}: the claims of {sentence.sentence_id} could not be found again"
        assert all(c.basis is FactBasis.MISSING for c in behind), sentence.rendered_text
