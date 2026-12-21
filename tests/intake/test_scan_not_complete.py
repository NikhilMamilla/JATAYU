"""T-INT-17..: item 38(a): a scan that did not complete is named in Intake's `missing` (stacked on #316).

#316 marks a failed, incomplete or row-limited scan as an `EXTRACTION_FAILED` issue with stage `SCAN`. Intake turned it
into a HIGH MISSING finding but still reported status OK, so nothing in the run said "this document was not fully
scanned". Now each document with such an issue adds `SCAN_NOT_COMPLETE:<doc_id>` to `missing`, which makes Intake
INCONCLUSIVE. That blocks nothing by itself (CCR-008's `CHK_SCAN_SIGNAL` does the blocking); the seeded scenarios run
no scan, so their Intake output must not change at all."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.intake.test_intake_agent import FakeIngest, profile, report, run, seed_with_applicant
from tests.orchestrator.conftest import FakeClock as GraphClock
from tests.orchestrator.conftest import seed_case_from_bundle
from tests.store.conftest import FakeClock

from saakshya.agents.intake import agent
from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus, CaseStatus
from saakshya.contracts.ports import IngestionIssue
from saakshya.orchestrator import graph
from saakshya.store import lifecycle
from saakshya.store.db import connect_and_migrate

pytestmark = pytest.mark.unit

PREFIX = "SCAN_NOT_COMPLETE:"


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


def scan_issue(doc_id: str, code: str = "E-ING-005") -> IngestionIssue:
    return IngestionIssue(
        doc_id=doc_id, code="EXTRACTION_FAILED", params={"stage": "SCAN", "error_code": code}
    )


def text_issue(doc_id: str) -> IngestionIssue:
    return IngestionIssue(
        doc_id=doc_id, code="EXTRACTION_FAILED", params={"stage": "TEXT", "error_code": "E-ING-010"}
    )


# -- the golden pin: the seeded path runs no scan, so Intake's output is unchanged ---------------------------------
def intake_output_through_the_graph(builder: object) -> AgentOutput:
    """Run the real graph on a seeded scenario and capture what the real Intake agent returned."""
    clock = GraphClock()
    connection = connect_and_migrate(":memory:")
    captured: list[AgentOutput] = []

    def spy(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        out = agent.run(ctx, inp)
        captured.append(out)
        return out

    try:
        bundle, _label = builder(1)  # type: ignore[operator]
        case_id = seed_case_from_bundle(connection, clock, bundle)
        lifecycle.start_run(connection, clock, case_id, request_id="req-1")
        graph.run_once(
            connection,
            clock,
            case_id=case_id,
            run_no=1,
            run_id=f"RUN-{case_id}-0001",
            correlation_id="corr-1",
            agents={AgentName.INTAKE: spy},
        )
    finally:
        connection.close()
    (out,) = captured
    return out


def fingerprint(out: AgentOutput) -> str:
    """A hash of everything the agent returned except how long it took (the test clock moves)."""
    data = out.model_dump(mode="json", exclude={"duration_ms"})
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


GOLDEN = {  # taken from Intake as it was before item 38(a), on integration 73e7126 plus #316; stable across runs
    "A": "376dd2832f02e2fc2068805e225964de3388419cea307fb45056090f9898bdc7",
    "B": "60dda3cb8d700b5ede2ef618df3d02ea726a10d7cbc80ff6050af9332ec364cc",
    "C": "fb461fd993691d73c2562b1100d46f9e5633fe0705a9200ba408ed9978b0e1e5",
}


@pytest.mark.parametrize(
    ("name", "builder"),
    [("A", build_scenario_a), ("B", build_scenario_b), ("C", build_scenario_c)],
)
def test_int_17_the_seeded_scenarios_have_the_intake_output_they_had_before_this_change(
    name: str, builder: object
) -> None:
    out = intake_output_through_the_graph(builder)
    assert not any(
        item.startswith(PREFIX) for item in out.missing
    )  # no scan ran, so none is incomplete
    assert fingerprint(out) == GOLDEN[name], f"{name}: {fingerprint(out)}"


# -- the behaviour -------------------------------------------------------------------------------------------------
def test_int_18_a_scan_that_did_not_complete_is_named_in_missing_and_intake_is_inconclusive(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    seed_with_applicant(conn, clock)
    out = run(conn, clock, FakeIngest(report(quality=(scan_issue("DOC-SCN", "E-ING-001"),))))
    assert out.missing == (PREFIX + "DOC-SCN",)
    assert out.status is AgentStatus.INCONCLUSIVE
    (finding,) = out.findings  # the HIGH MISSING finding of #316 is still raised, unchanged
    assert (finding.code, finding.params["stage"]) == ("EXTRACTION_FAILED", "SCAN")


def test_int_19_every_document_is_named_once_and_in_a_stable_order(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    seed_with_applicant(conn, clock)
    issues = (
        scan_issue("DOC-B"),
        scan_issue("DOC-A", "E-ING-003"),
        scan_issue("DOC-B", "E-ING-001"),
    )
    out = run(conn, clock, FakeIngest(report(quality=issues)))
    assert out.missing == (PREFIX + "DOC-A", PREFIX + "DOC-B")  # sorted, one entry per document


def test_int_20_only_a_scan_stage_issue_names_a_scan_and_a_clean_scan_names_none(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    seed_with_applicant(conn, clock)
    parse_failure = run(conn, clock, FakeIngest(report(quality=(text_issue("DOC-P"),))))
    assert not any(
        item.startswith(PREFIX) for item in parse_failure.missing
    )  # a parse failure is not a scan
    clean = run(conn, clock, FakeIngest(report()))
    assert clean.missing == () and clean.status is AgentStatus.OK


def test_int_21_documents_not_read_keep_their_own_entries_and_come_first(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """Item 41 will read `DOCUMENT_NOT_READ:<doc_id>`; it must not move or change."""
    seed_with_applicant(conn, clock)
    bad = profile("DOC-BAD", "REJECTED", "E-UPL-002")
    out = run(conn, clock, FakeIngest(report(documents=(bad,), quality=(scan_issue("DOC-SCN"),))))
    assert out.missing == ("DOCUMENT_NOT_READ:DOC-BAD", PREFIX + "DOC-SCN")


def test_int_22_the_entry_blocks_and_routes_nothing_the_run_still_reaches_the_human_gate(
    tmp_path: Path,
) -> None:
    """Intake INCONCLUSIVE on its own blocks nothing and does not route to NEEDS_DOCS (CCR-008's objection does the
    blocking). Real graph, real store, every registered agent; then the case and the review packet are read through
    the real API services (`LifecycleServices`), which never read an agent's status or its `missing` list."""
    from saakshya.api.lifecycle_services import LifecycleServices

    clock = GraphClock()
    path = str(tmp_path / "case.sqlite3")
    connection = connect_and_migrate(path)
    seen: list[AgentOutput] = []

    class Port:
        def ingest_case(self, case_id: str, run_no: int):  # type: ignore[no-untyped-def]
            from saakshya.contracts.ports import IngestionReport

            return IngestionReport(
                case_id=case_id,
                run_no=run_no,
                documents=(),
                signals=(),
                quality=(scan_issue("DOC-SCN"),),
            )

    def spy(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        out = agent.run(ctx, inp)
        seen.append(out)
        return out

    try:
        bundle, _label = build_scenario_a(1)
        case_id = seed_case_from_bundle(connection, clock, bundle)
        lifecycle.start_run(connection, clock, case_id, request_id="req-1")
        state = graph.run_once(
            connection,
            clock,
            case_id=case_id,
            run_no=1,
            run_id=f"RUN-{case_id}-0001",
            correlation_id="corr-1",
            agents={AgentName.INTAKE: spy},
            ingest=Port(),  # type: ignore[arg-type]
        )
    finally:
        connection.close()
    (out,) = seen
    assert out.status is AgentStatus.INCONCLUSIVE and PREFIX + "DOC-SCN" in out.missing
    assert state.status is CaseStatus.AWAITING_APPROVAL  # not NEEDS_DOCS, not AGENT_FAILED
    services = LifecycleServices(path, clock)  # type: ignore[arg-type]
    detail = services.get_case(case_id)
    assert detail is not None and detail.status == "AWAITING_APPROVAL"
    services.get_review_packet(case_id)  # renders (a packet, or none yet) without raising
