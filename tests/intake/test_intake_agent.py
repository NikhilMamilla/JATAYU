"""T-INT-01..: the real Intake agent (W2-HK-06 part 4), on a real in-memory store, through the real
writer and reader, with a fake ingest port (the orchestrator wiring is R-HK-01)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import pytest
from tests.finance import store_case
from tests.store.conftest import FakeClock

from saakshya.agents.intake import agent
from saakshya.contracts.agent_io import AgentOutput
from saakshya.contracts.documents import DocumentProfile
from saakshya.contracts.enums import AgentName, AgentStatus, ExtractionSource, FactBasis, Severity
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.ports import IngestionIssue, IngestionReport, ScanSignal, ScanSignalKind
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import evidence as evidence_repo

pytestmark = pytest.mark.unit

T_ID = make_ev_id(store_case.DOC_SHA, "T", 1, 1)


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


class FakeIngest:
    def __init__(self, report: IngestionReport | None = None, *, raises: bool = False) -> None:
        self.report, self.raises = report, raises

    def ingest_case(self, case_id: str, run_no: int) -> IngestionReport:
        if self.raises:
            raise RuntimeError("SYNTHETIC SECRET DOCUMENT TEXT")
        assert self.report is not None
        return self.report


def report(**kw: Any) -> IngestionReport:
    return IngestionReport(case_id=store_case.CASE_ID, run_no=store_case.RUN_NO, **kw)


def profile(doc_id: str, status: Any, code: str | None = None) -> DocumentProfile:
    return DocumentProfile(
        doc_id=doc_id,
        case_id=store_case.CASE_ID,
        run_no=1,
        parse_status=status,
        error_code=code,
        encrypted=False,
        revision_count=1,
        pages_text=1,
        pages_ocr=0,
        classifier_confidence_pct=100,
        classified_by="OFFICER",
    )


def run(
    conn: sqlite3.Connection, fake_clock: FakeClock, ingest: FakeIngest | None, **ctx_changes: Any
) -> AgentOutput:
    ctx = replace(
        store_case.context(conn, fake_clock, AgentName.INTAKE), ingest=ingest, **ctx_changes
    )
    return agent.run(ctx, store_case.agent_input(AgentName.INTAKE))


def stored(conn: sqlite3.Connection) -> tuple[Finding, ...]:
    return StoreCaseReader(conn, case_id=store_case.CASE_ID, run_no=store_case.RUN_NO).findings()


def seed_with_applicant(conn: sqlite3.Connection, clock: FakeClock) -> None:
    store_case.seed(conn, clock, statements=(store_case.statement(),), statement_evidence=True)


def test_int_01_the_agent_is_real() -> None:
    assert agent.IS_STUB is False and agent.AGENT is AgentName.INTAKE
    assert "REAL" in (agent.__doc__ or "")


def test_int_02_without_the_ingest_port_it_says_so_and_does_not_pretend(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    seed_with_applicant(conn, clock)
    out = run(conn, clock, None)
    assert out.status is AgentStatus.INCONCLUSIVE
    assert out.missing == (agent.MISSING_INGESTION,)
    assert out.findings == () and stored(conn) == ()


def test_int_03_a_case_with_no_applicant_bank_statement_is_inconclusive_with_doc_missing(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    store_case.seed(conn, clock)  # a case, no statements
    out = run(conn, clock, FakeIngest(report()))
    assert out.status is AgentStatus.INCONCLUSIVE
    assert agent.MISSING_APPLICANT_STATEMENT in out.missing
    (finding,) = out.findings
    assert (finding.code, finding.basis, finding.severity) == (
        "DOC_MISSING",
        FactBasis.MISSING,
        Severity.HIGH,
    )
    assert finding.params == {"doc_type": "BANK_STATEMENT", "no_txn_reason": "DOC_MISSING"}
    assert [f.finding_id for f in stored(conn)] == [
        finding.finding_id
    ]  # written through the real writer


def test_int_04_a_balance_break_becomes_a_contradiction_citing_the_row(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    seed_with_applicant(conn, clock)
    issue = IngestionIssue(
        doc_id="DOC-STUB01",
        code="BALANCE_BREAK",
        params={"break_kind": "ROW", "stated_paise": 500, "computed_paise": 400, "diff_paise": 100},
        ev_ids=(T_ID,),
    )
    out = run(conn, clock, FakeIngest(report(quality=(issue,))))
    assert out.status is AgentStatus.OK and out.missing == ()
    (finding,) = out.findings
    assert (finding.code, finding.basis, finding.severity) == (
        "BALANCE_BREAK",
        FactBasis.CONTRADICTION,
        Severity.HIGH,
    )
    assert finding.ev_ids == (T_ID,) and finding.params["diff_paise"] == 100
    assert finding.params["doc_id"] == "DOC-STUB01"
    assert len(stored(conn)) == 1


def test_int_05_a_document_that_was_not_read_is_named_and_its_failure_is_a_finding(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    seed_with_applicant(conn, clock)
    issue = IngestionIssue(
        doc_id="DOC-BAD",
        code="EXTRACTION_FAILED",
        params={"stage": "TEXT", "error_code": "E-UPL-002"},
    )
    bad = profile("DOC-BAD", "REJECTED", "E-UPL-002")
    out = run(conn, clock, FakeIngest(report(documents=(bad,), quality=(issue,))))
    assert out.status is AgentStatus.INCONCLUSIVE
    assert out.missing == ("DOCUMENT_NOT_READ:DOC-BAD",)
    (finding,) = out.findings
    assert (finding.code, finding.basis) == ("EXTRACTION_FAILED", FactBasis.MISSING)
    assert finding.params == {
        "stage": "TEXT",
        "error_code": "E-UPL-002",
        "no_txn_reason": "EXTRACTION_FAILED",
        "doc_id": "DOC-BAD",
    }


def test_int_06_a_parsed_document_is_not_missing(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    seed_with_applicant(conn, clock)
    out = run(conn, clock, FakeIngest(report(documents=(profile("DOC-STUB01", "PARSED"),))))
    assert (out.status, out.missing, out.findings) == (AgentStatus.OK, (), ())


def _signal_evidence(conn: sqlite3.Connection, rows: list[int]) -> list[str]:
    ids = []
    for row in rows:
        ev_id = make_ev_id(store_case.DOC_SHA, "S", 1, row)
        evidence_repo.insert_evidence(
            conn,
            Evidence(
                ev_id=ev_id,
                case_id=store_case.CASE_ID,
                doc_id="DOC-STUB01",
                page=1,
                row=row,
                kind="S",
                extraction_source=ExtractionSource.RULE,
                text_excerpt="signal",
                created_run_no=1,
            ),
        )
        ids.append(ev_id)
    return ids


def test_int_07_scan_signals_become_findings_fraud_can_cite(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    seed_with_applicant(conn, clock)
    s = _signal_evidence(conn, [1, 2, 3, 4, 5])

    def signal(ev: str, kind: ScanSignalKind, severity: Severity, detector: str) -> ScanSignal:
        return ScanSignal(
            ev_id=ev,
            doc_id="DOC-STUB01",
            signal_kind=kind,
            page=1,
            severity=severity,
            detector_id=detector,
            detail="synthetic",
        )

    signals = (
        signal(s[0], ScanSignalKind.HIDDEN_TEXT_WHITE, Severity.MEDIUM, "hidden.contrast.v1"),
        signal(s[1], ScanSignalKind.HIDDEN_TEXT_WHITE, Severity.LOW, "hidden.contrast.v1"),
        signal(s[2], ScanSignalKind.METADATA_ANOMALY, Severity.LOW, "meta.v1"),
        signal(s[3], ScanSignalKind.JAVASCRIPT_ACTION, Severity.MEDIUM, "active.js.v1"),
        signal(s[4], ScanSignalKind.INJECTION_PHRASE, Severity.LOW, "phrase.rule3.v1"),
    )
    out = run(conn, clock, FakeIngest(report(signals=signals)))
    by_code = {f.code: f for f in out.findings}
    assert set(by_code) == {"HIDDEN_TEXT", "TAMPER_METADATA", "ACTIVE_CONTENT", "INJECTION_PHRASE"}
    hidden = by_code["HIDDEN_TEXT"]
    assert (
        hidden.params["signal_count"] == 2 and hidden.severity is Severity.MEDIUM
    )  # the higher of two
    assert hidden.ev_ids == (s[0], s[1]) and hidden.basis is FactBasis.RISK_INDICATOR
    assert by_code["TAMPER_METADATA"].params == {
        "doc_id": "DOC-STUB01",
        "signal_kind": "METADATA_ANOMALY",
        "signal_count": 1,
    }
    assert by_code["ACTIVE_CONTENT"].params == {
        "doc_id": "DOC-STUB01",
        "signal_kind": "JAVASCRIPT_ACTION",
    }
    assert by_code["INJECTION_PHRASE"].params == {
        "doc_id": "DOC-STUB01",
        "phrase_id": "phrase.rule3.v1",
    }
    assert len(stored(conn)) == 4


def test_int_08_ingestion_raising_is_a_failed_run_never_a_raise_and_never_its_message(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    seed_with_applicant(conn, clock)
    out = run(conn, clock, FakeIngest(raises=True))
    assert out.status is AgentStatus.FAILED and out.findings == ()
    assert [e.code for e in out.errors] == [agent.ERROR_INGESTION]
    assert "SECRET" not in repr(out)


def test_int_09_a_write_that_fails_is_a_failed_run_never_a_raise(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    seed_with_applicant(conn, clock)
    unknown = make_ev_id(
        "f" * 64, "T", 1, 1
    )  # not in the store: the real writer refuses the finding
    issue = IngestionIssue(
        doc_id="DOC-X",
        code="BALANCE_BREAK",
        params={"break_kind": "ROW", "stated_paise": 1, "computed_paise": 0, "diff_paise": 1},
        ev_ids=(unknown,),
    )
    out = run(conn, clock, FakeIngest(report(quality=(issue,))))
    assert out.status is AgentStatus.FAILED and [e.code for e in out.errors] == [agent.ERROR_WRITE]
    assert out.findings == ()


def test_int_10_a_replay_writes_the_same_ids_and_changes_nothing(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    store_case.seed(conn, clock)
    first = run(conn, clock, FakeIngest(report()))
    second = run(conn, clock, FakeIngest(report()))
    untimed = {"duration_ms": 0}  # the fake clock moves between runs; everything else must match
    assert first.model_copy(update=untimed) == second.model_copy(update=untimed)
    assert first.findings[0].finding_id == second.findings[0].finding_id
    assert len(stored(conn)) == 1  # the second write of the same finding was a no-op


def test_int_11_the_agent_never_touches_the_llm(conn: sqlite3.Connection, clock: FakeClock) -> None:
    # store_case.context gives an LLM that raises if used: an INCONCLUSIVE (not FAILED) run proves it
    store_case.seed(conn, clock)
    assert run(conn, clock, FakeIngest(report())).status is AgentStatus.INCONCLUSIVE


def test_int_12_the_registry_resolves_intake_to_the_real_agent() -> None:
    from saakshya.orchestrator import registry

    assert registry.resolve(AgentName.INTAKE) is agent.run


def test_int_13_a_clock_that_fails_at_the_end_never_hides_the_outcome(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    store_case.seed(conn, clock)
    calls = {"n": 0}

    class Clock:
        def now(self) -> Any:
            calls["n"] += 1
            if calls["n"] > 1:
                raise RuntimeError("clock")
            return clock.now()

    out = run(conn, clock, FakeIngest(report()), clock=Clock())
    assert out.status is AgentStatus.INCONCLUSIVE and out.duration_ms == 0


def test_int_14_a_clock_that_fails_at_the_start_is_a_failed_run(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    store_case.seed(conn, clock)

    class Broken:
        def now(self) -> Any:
            raise RuntimeError("clock")

    out = run(conn, clock, FakeIngest(report()), clock=Broken())
    assert out.status is AgentStatus.FAILED and out.duration_ms == 0


def test_int_15_an_issue_code_the_agent_does_not_handle_is_named_never_dropped(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    seed_with_applicant(conn, clock)
    issue = IngestionIssue(doc_id="DOC-STUB01", code="PAGE_SEQUENCE", params={"issue": "SKIP"})
    out = run(conn, clock, FakeIngest(report(quality=(issue, issue))))
    assert out.status is AgentStatus.INCONCLUSIVE
    assert out.missing == ("UNHANDLED_ISSUE:PAGE_SEQUENCE",)
    assert out.findings == ()


def test_int_16_a_scan_stage_issue_becomes_a_high_missing_finding_that_says_scan(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """CCR-008: the Challenger tells a failed scan from a parse failure by the finding's `stage` param."""
    seed_with_applicant(conn, clock)
    issue = IngestionIssue(
        doc_id="DOC-SCN",
        code="EXTRACTION_FAILED",
        params={"stage": "SCAN", "error_code": "E-ING-005"},
    )
    out = run(conn, clock, FakeIngest(report(quality=(issue,))))
    (finding,) = out.findings
    assert (finding.code, finding.basis, finding.severity.value) == (
        "EXTRACTION_FAILED",
        FactBasis.MISSING,
        "HIGH",
    )
    assert finding.params["stage"] == "SCAN" and finding.params["error_code"] == "E-ING-005"


def test_int_17_the_message_about_changed_rows_carries_only_rows_and_is_written_once(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    seed_with_applicant(conn, clock)
    page = store_case.statement().doc_ev_id  # evidence of the document, not of a row
    params: dict[str, str | int | bool] = {
        "break_kind": "ROW",
        "stated_paise": 5,
        "computed_paise": 4,
        "diff_paise": 1,
    }
    issue = IngestionIssue(
        doc_id="DOC-STUB01", code="BALANCE_BREAK", params=params, ev_ids=(page, T_ID)
    )
    first = run(conn, clock, FakeIngest(report(quality=(issue,))))
    again = run(conn, clock, FakeIngest(report(quality=(issue,))))
    (message,) = first.messages
    assert message.ev_ids == (T_ID,) and again.messages == first.messages
    assert conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 1


def test_int_18_figures_that_stop_adding_up_name_the_page_and_row_and_what_to_ask_for(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """H3: the refusal says the figures do not add up and where. It does not say the file was tampered with."""
    seed_with_applicant(conn, clock)
    issue = IngestionIssue(
        doc_id="DOC-C2",
        code="EXTRACTION_FAILED",
        params={"stage": "TEXT", "error_code": "E-ING-009", "page": 3, "row": 2},
    )
    bad = profile("DOC-C2", "FAILED", "E-ING-009")
    out = run(conn, clock, FakeIngest(report(documents=(bad,), quality=(issue,))))
    (finding,) = out.findings
    assert (finding.code, finding.severity.value) == ("EXTRACTION_FAILED", "HIGH")
    assert finding.params == {
        "stage": "TEXT",
        "error_code": "E-ING-009",
        "no_txn_reason": "EXTRACTION_FAILED",
        "doc_id": "DOC-C2",
        "page": 3,
        "row": 2,
    }
    assert finding.summary == (
        "The figures in this bank statement do not add up near page 3, row 2, so it was not used. "
        "Ask the customer for a fresh copy of the statement from the bank."
    )
    assert "tamper" not in finding.summary.lower() and "fraud" not in finding.summary.lower()


def test_int_18b_figures_that_cannot_say_where_name_no_place(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """Review of #476: a refusal with no page and row gives no page or row and no guessed place."""
    seed_with_applicant(conn, clock)
    issue = IngestionIssue(
        doc_id="DOC-C2",
        code="EXTRACTION_FAILED",
        params={"stage": "TEXT", "error_code": "E-ING-009"},
    )
    bad = profile("DOC-C2", "FAILED", "E-ING-009")
    (finding,) = run(conn, clock, FakeIngest(report(documents=(bad,), quality=(issue,)))).findings
    assert "page" not in finding.params and "row" not in finding.params
    assert finding.summary == agent.SUMMARY["EXTRACTION_FAILED"]


def test_int_19_a_layout_we_do_not_support_keeps_its_own_words(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    seed_with_applicant(conn, clock)
    issue = IngestionIssue(
        doc_id="DOC-S1",
        code="EXTRACTION_FAILED",
        params={"stage": "TEXT", "error_code": "E-ING-004"},
    )
    out = run(
        conn,
        clock,
        FakeIngest(report(documents=(profile("DOC-S1", "FAILED", "E-ING-004"),), quality=(issue,))),
    )
    (finding,) = out.findings
    assert finding.summary == "Part of a document could not be extracted and was not used."
    assert "page" not in finding.params and "row" not in finding.params


@pytest.mark.parametrize(
    ("issue", "printed", "said"),
    [
        (
            "MISSING",
            "1, 2, 3, 4 of 5",
            "The pages of this bank statement are numbered 1, 2, 3, 4 of 5, so a page is missing. Its rows are not "
            "in the analysis. Ask the customer for the full statement from the bank.",
        ),
        (
            "DUPLICATE_PAGE",
            "1, 2, 2, 3 of 3",
            "The pages of this bank statement are numbered 1, 2, 2, 3 of 3, so a page appears twice. Ask the "
            "customer for the statement as the bank sent it.",
        ),
        (
            "OUT_OF_ORDER",
            "1, 3, 2 of 3",
            "The pages of this bank statement are numbered 1, 3, 2 of 3, so the pages are not in order. Ask the "
            "customer for the statement as the bank sent it.",
        ),
    ],
)
def test_int_20_pages_missing_repeated_or_out_of_order_are_named_on_the_pages(
    conn: sqlite3.Connection, clock: FakeClock, issue: str, printed: str, said: str
) -> None:
    """H4. A risk indicator that cites the pages (kind P), never a guess at what the missing page held."""
    seed_with_applicant(conn, clock)
    page = store_case.statement().doc_ev_id
    found = IngestionIssue(
        doc_id="DOC-STUB01",
        code="PAGE_SEQUENCE",
        params={"issue": issue, "printed_numbers": printed},
        ev_ids=(page,),
    )
    out = run(conn, clock, FakeIngest(report(quality=(found,))))
    (finding,) = out.findings
    assert (finding.code, finding.basis, finding.severity) == (
        "PAGE_SEQUENCE",
        FactBasis.RISK_INDICATOR,
        Severity.MEDIUM,
    )
    assert finding.params == {"issue": issue, "printed_numbers": printed, "doc_id": "DOC-STUB01"}
    assert finding.ev_ids == (page,)
    assert finding.summary == said
    assert not [m for m in out.missing if m.startswith(agent.UNHANDLED_PREFIX)]


def test_int_21_a_statement_of_pictures_says_so_and_what_to_ask_for(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    seed_with_applicant(conn, clock)
    issue = IngestionIssue(
        doc_id="DOC-PIC",
        code="EXTRACTION_FAILED",
        params={"stage": "TEXT", "error_code": "E-ING-011"},
    )
    (finding,) = run(conn, clock, FakeIngest(report(quality=(issue,)))).findings
    assert finding.summary == (
        "A page of this document is a picture (a scan or a photo). The app does not read pictures, so the "
        "document was not used. Ask the customer for the original PDF, not a scan or a photo."
    )


def test_int_22_no_usable_statement_does_not_say_none_was_uploaded(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """A statement that was sent but could not be read also leaves the case with no statement of the applicant."""
    store_case.seed(conn, clock)
    (finding,) = run(conn, clock, FakeIngest(report())).findings
    assert finding.code == "DOC_MISSING"
    assert finding.summary == "No bank statement of the applicant could be used."
