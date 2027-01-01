"""T-SVC-01..: the ingestion service for bank statements (W2-HK-06 part 3), against in-memory ports."""

from __future__ import annotations

import hashlib

import pytest
from synthetic.renderers import bank_statement as bs
from synthetic.renderers.bank_statement import Variant, render_bank_statement
from synthetic.renderers.gst_return import render_gst_return
from synthetic.scenarios.circular import build_scenario_b
from synthetic.scenarios.clean import build_scenario_a
from tests.ingestion.conftest import make_pdf, synthetic_key
from tests.ingestion.fakes import (
    FakeContexts,
    FakeOriginals,
    FakeReader,
    FakeStore,
    FakeWriter,
    failing_runner,
    in_process_runner,
)

from saakshya.contracts.documents import Document
from saakshya.contracts.enums import DocType
from saakshya.contracts.parsed import BankStatement
from saakshya.ingestion.service import IngestionService, StatementContext

pytestmark = pytest.mark.unit

CASE = "SYN-CASE-SVC-0001"
TEST_ONLY_FILE_KEY = synthetic_key("service")
A = build_scenario_a(1)[0].bank_statements[0]


def doc_for(
    doc_id: str, data: bytes, pages: int = 1, doc_type: DocType = DocType.BANK_STATEMENT
) -> Document:
    return Document(
        doc_id=doc_id,
        case_id=CASE,
        sha256=hashlib.sha256(data).hexdigest(),
        doc_type=doc_type,
        page_count=pages,
        size_bytes=len(data),
    )


def context_of(statement: BankStatement) -> StatementContext:
    return StatementContext(
        account_holder_key=statement.account_holder_key,
        account_no_hash=statement.account_no_hash,
        holder_role=statement.holder_role,
        account_type=statement.account_type,
    )


class Rig:
    """A service over fake ports, with the case's documents and original files."""

    def __init__(
        self,
        files: list[tuple[str, bytes, DocType]],
        contexts: dict[str, StatementContext | None] | None = None,
        runner: object = in_process_runner,
        fail_on: str | None = None,
        store: FakeStore | None = None,
    ) -> None:
        self.store = store or FakeStore()
        documents = [doc_for(doc_id, data, doc_type=kind) for doc_id, data, kind in files]
        self.documents = documents
        contexts = (
            contexts if contexts is not None else {d.doc_id: context_of(A) for d in documents}
        )
        self.service = IngestionService(
            readers=lambda _case: FakeReader(documents),
            originals=FakeOriginals(
                {d.sha256: data for d, (_, data, _) in zip(documents, files, strict=True)}
            ),
            writers=lambda case, run: FakeWriter(self.store, case, run, fail_on),
            contexts=FakeContexts(contexts),
            runner=runner,  # type: ignore[arg-type]
        )

    def run(self, run_no: int = 1):  # type: ignore[no-untyped-def]
        return self.service.ingest_case(CASE, run_no)


def statement_pdf(statement: BankStatement = A, **render: object) -> bytes:
    return render_bank_statement(statement, **render).pdf  # type: ignore[arg-type]


def bank(doc_id: str, data: bytes) -> tuple[str, bytes, DocType]:
    return (doc_id, data, DocType.BANK_STATEMENT)


def test_svc_01_a_statement_is_parsed_written_and_checkpointed_last() -> None:
    rig = Rig([bank("DOC-A-001", statement_pdf())])
    report = rig.run()
    (profile,) = report.documents
    assert (profile.parse_status, profile.error_code, profile.classified_by) == (
        "PARSED",
        None,
        "RULE",  # classified from the visible text, not taken from the officer's slot
    )
    assert report.quality == () and report.signals == ()
    assert rig.store.calls == [
        "write_evidence",
        "write_bank_statement",
        "write_profile",
        "mark_document_done",
    ]
    assert rig.store.done == {"DOC-A-001": "PARSED"}
    (stored,) = rig.store.statements.values()
    assert len(stored.transactions) == len(A.transactions)
    document = rig.documents[
        0
    ]  # the id comes from the uploaded file's own hash, never the fixture's
    assert stored.statement_id == f"STMT-{document.sha256[:6].upper()}-01"
    assert len(rig.store.evidence) == 1 + len(A.transactions)  # one page, one row each


def test_svc_02_the_same_case_ingested_twice_adds_no_rows_and_changes_nothing() -> None:
    rig = Rig([bank("DOC-A-001", statement_pdf())])
    first = rig.run()
    after_first = (
        dict(rig.store.evidence),
        dict(rig.store.statements),
        dict(rig.store.profiles),
        dict(rig.store.done),
    )
    changes = rig.store.changes
    second = rig.run()
    assert second == first
    assert (
        rig.store.evidence,
        rig.store.statements,
        rig.store.profiles,
        rig.store.done,
    ) == after_first
    assert rig.store.changes == changes  # zero inserts and zero changed values on replay


def test_svc_03_a_worker_killed_between_the_rows_and_the_checkpoint_recovers_with_no_change() -> (
    None
):
    clean = Rig([bank("DOC-A-001", statement_pdf())])
    clean.run()
    store = FakeStore()
    crashing = Rig([bank("DOC-A-001", statement_pdf())], fail_on="mark_document_done", store=store)
    with pytest.raises(RuntimeError, match="store is down"):
        crashing.run()
    assert (
        store.evidence and store.statements and store.profiles and store.done == {}
    )  # rows, no checkpoint
    changes = store.changes
    Rig(
        [bank("DOC-A-001", statement_pdf())], store=store
    ).run()  # the next run: re-parse and upsert
    assert store.done == {"DOC-A-001": "PARSED"}
    assert store.changes == changes + 1  # only the checkpoint is new; the rows were already there
    assert (store.evidence, store.statements) == (clean.store.evidence, clean.store.statements)


def test_svc_04_a_failed_document_does_not_stop_the_others() -> None:
    gst_pdf = render_gst_return(build_scenario_a(1)[0].gst_returns[0]).pdf
    gst = ("DOC-B-GST", gst_pdf, DocType.GST_RETURN_3B)
    rig = Rig([bank("DOC-C-BAD", b"this is not a pdf"), gst, bank("DOC-A-001", statement_pdf())])
    report = rig.run()
    status = {p.doc_id: (p.parse_status, p.error_code) for p in report.documents}
    assert status == {
        "DOC-A-001": ("PARSED", None),
        "DOC-B-GST": ("PARSED", None),
        "DOC-C-BAD": ("REJECTED", "E-UPL-002"),
    }
    assert [p.doc_id for p in report.documents] == sorted(status)  # deterministic order
    assert set(rig.store.done) == set(status)  # every document, failed or not, is checkpointed
    codes = {
        (i.doc_id, i.params["error_code"], i.params["stage"])
        for i in report.quality
        if i.code == "EXTRACTION_FAILED"
    }
    assert codes == {("DOC-C-BAD", "E-UPL-002", "TEXT")}


def test_svc_05_an_encrypted_statement_needs_a_password_and_nothing_is_guessed() -> None:
    rig = Rig([bank("DOC-A-ENC", make_pdf(encrypt_password=TEST_ONLY_FILE_KEY))])
    report = rig.run()
    (profile,) = report.documents
    assert (profile.parse_status, profile.error_code) == ("NEEDS_PASSWORD", "E-UPL-003")
    # Intake must be able to name it, so it is an issue too, not only a profile status
    assert [(i.code, i.params["error_code"]) for i in report.quality] == [
        ("EXTRACTION_FAILED", "E-UPL-003")
    ]
    assert rig.store.statements == {} and rig.store.done == {"DOC-A-ENC": "NEEDS_PASSWORD"}


def test_svc_06_a_tampered_row_becomes_a_balance_break_citing_that_exact_row() -> None:
    rig = Rig([bank("DOC-A-001", statement_pdf(variant=Variant.TAMPERED, row=7))])
    report = rig.run()
    breaks = [i for i in report.quality if i.code == "BALANCE_BREAK"]
    row_breaks = [i for i in breaks if i.params["break_kind"] == "ROW"]
    assert len(row_breaks) == 1 and report.documents[0].parse_status == "PARSED"
    (cited,) = row_breaks[0].ev_ids
    stored = next(iter(rig.store.statements.values()))
    assert cited == stored.transactions[7].ev_id
    assert abs(int(row_breaks[0].params["diff_paise"])) == bs.DEFAULT_TAMPER_DELTA_PAISE
    # the printed number is stored as printed, never repaired
    assert (
        stored.transactions[7].amount_paise
        == A.transactions[7].amount_paise + bs.DEFAULT_TAMPER_DELTA_PAISE
    )


def test_svc_07_a_deleted_last_row_is_a_closing_break_citing_the_last_printed_row() -> None:
    last = len(A.transactions) - 1
    rig = Rig([bank("DOC-A-001", statement_pdf(variant=Variant.DELETED, row=last))])
    report = rig.run()
    closing = [i for i in report.quality if i.params.get("break_kind") == "CLOSING"]
    assert len(closing) == 1
    stored = next(iter(rig.store.statements.values()))
    assert closing[0].ev_ids == (
        stored.transactions[-1].ev_id,
    )  # a T id, as BALANCE_BREAK requires


def test_svc_08_a_value_the_parser_refused_is_a_partial_parse_with_an_extraction_issue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = A.transactions[3].amount_paise
    real = bs.inr
    monkeypatch.setattr(bs, "inr", lambda p: "1.234,56" if p == target else real(p))
    rig = Rig([bank("DOC-A-001", statement_pdf())])
    report = rig.run()
    assert report.documents[0].parse_status == "PARTIAL"
    issues = [i for i in report.quality if i.code == "EXTRACTION_FAILED"]
    assert issues and {i.params["error_code"] for i in issues} == {"E-ING-008"}
    page_ids = {e.ev_id for e in rig.store.evidence.values() if e.kind == "P"}
    assert all(set(i.ev_ids) <= page_ids for i in issues)  # cites the page, not a made-up row
    assert any(i.code == "BALANCE_BREAK" for i in report.quality)  # and the missing row shows


@pytest.mark.parametrize(
    ("label", "kwargs", "code"),
    [
        ("the child timed out", {"runner": failing_runner("E-ING-001")}, "E-ING-001"),
        ("the child hit its memory cap", {"runner": failing_runner("E-ING-002")}, "E-ING-002"),
        ("the child crashed", {"runner": failing_runner("E-ING-003")}, "E-ING-003"),
        (
            "the slot did not say who holds the account",
            {"contexts": {"DOC-A-001": None}},
            "E-ING-010",
        ),
        (
            "the account hash is not a hash",
            {
                "contexts": {
                    "DOC-A-001": StatementContext("HOLDER-KEY-001", "nope", "APPLICANT", "CURRENT")
                }
            },
            "E-ING-010",
        ),
    ],
)
def test_svc_09_every_failure_is_a_profile_a_code_and_a_checkpoint_never_a_raise(
    label: str, kwargs: dict[str, object], code: str
) -> None:
    rig = Rig([bank("DOC-A-001", statement_pdf())], **kwargs)  # type: ignore[arg-type]
    report = rig.run()
    (profile,) = report.documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", code), label
    assert rig.store.done == {"DOC-A-001": "FAILED"} and rig.store.statements == {}, label


def test_svc_10_a_missing_original_file_fails_that_document_only() -> None:
    rig = Rig([bank("DOC-A-001", statement_pdf())])
    rig.service._originals.files.clear()  # type: ignore[attr-defined]
    (profile,) = rig.run().documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-003")


def test_svc_11_a_store_failure_is_raised_not_swallowed_and_nothing_is_checkpointed() -> None:
    rig = Rig([bank("DOC-A-001", statement_pdf())], fail_on="write_evidence")
    with pytest.raises(RuntimeError, match="store is down"):
        rig.run()
    assert rig.store.done == {} and rig.store.calls == []


def test_svc_12_the_report_carries_no_narration_or_document_text() -> None:
    rig = Rig([bank("DOC-A-001", statement_pdf(variant=Variant.TAMPERED, row=7))])
    report = rig.run()
    flat = repr((report.quality, report.documents))
    assert all(t.narration not in flat for t in A.transactions)


def test_svc_13_two_scenario_b_statements_in_one_case_are_both_ingested() -> None:
    statements = build_scenario_b(1)[0].bank_statements
    files = [bank(f"DOC-B-{i}", statement_pdf(s)) for i, s in enumerate(statements)]
    contexts = {f"DOC-B-{i}": context_of(s) for i, s in enumerate(statements)}
    rig = Rig(files, contexts=contexts)
    report = rig.run()
    assert [p.parse_status for p in report.documents] == ["PARSED"] * 3
    assert len(rig.store.statements) == 3


def test_svc_14_the_real_child_process_path_works_end_to_end() -> None:
    from saakshya.ingestion.child.parent import run_in_child

    rig = Rig([bank("DOC-A-001", statement_pdf())], runner=run_in_child)
    report = rig.run()
    assert [(p.parse_status, p.error_code) for p in report.documents] == [("PARSED", None)]
    assert rig.store.done == {"DOC-A-001": "PARSED"}


def test_svc_15_a_case_with_no_documents_ingests_to_an_empty_report() -> None:
    report = Rig([]).run()
    assert (report.documents, report.quality, report.signals) == ((), (), ())


def test_svc_16_a_valid_pdf_with_no_statement_table_fails_as_an_unsupported_layout() -> None:
    rig = Rig([bank("DOC-A-NOTABLE", make_pdf(pages=2))])
    (profile,) = rig.run().documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-004")
    assert rig.store.statements == {} and rig.store.done == {"DOC-A-NOTABLE": "FAILED"}


def test_svc_17_each_break_kind_cites_the_right_evidence() -> None:
    from saakshya.ingestion.bank_evidence import BankConversion
    from saakshya.ingestion.child.results import BreakReport
    from saakshya.ingestion.child.tasks import _statement_report
    from saakshya.ingestion.parsers.bank.parse import parse_bank_statement
    from saakshya.ingestion.service import _issues_for

    parsed = parse_bank_statement(statement_pdf())
    assert parsed.statement is not None
    report = _statement_report(parsed.statement).model_copy(
        update={
            "breaks": (
                BreakReport(kind="ROW", index=2, stated_paise=1, computed_paise=0),
                BreakReport(kind="OPENING", index=None, stated_paise=1, computed_paise=0),
                BreakReport(kind="CLOSING", index=None, stated_paise=1, computed_paise=0),
                BreakReport(kind="TOTAL_DEBITS", index=None, stated_paise=1, computed_paise=0),
            )
        }
    )
    from saakshya.ingestion import evidence_builder as eb

    sha = "ab" * 32
    rows = tuple(eb.transaction_ev_id(sha, 1, n) for n in (1, 2, 3))
    pages = (eb.page_ev_id(sha, 1), eb.page_ev_id(sha, 2))
    document = doc_for("DOC-X", b"x")
    conversion = BankConversion(None, (), rows, pages, None, "ok")
    cited = {i.params["break_kind"]: i.ev_ids for i in _issues_for(document, report, conversion)}
    assert cited == {
        "ROW": (rows[2],),  # the broken row itself
        "OPENING": (rows[0],),  # the first row starts from the opening
        "CLOSING": (rows[-1],),  # the last row ends at the closing
        "TOTAL_DEBITS": (rows[-1],),
    }
    # no rows at all: there is no T id to cite, so each break is a conflicting-values extraction issue
    empty = BankConversion(None, (), (), pages, None, "ok")
    issues = _issues_for(document, report.model_copy(update={"breaks": report.breaks[1:]}), empty)
    assert {(i.code, i.params["error_code"], i.params["stage"]) for i in issues} == {
        ("EXTRACTION_FAILED", "E-ING-009", "TABLE")
    }
    assert all(i.ev_ids == (pages[-1],) for i in issues)


@pytest.mark.parametrize("fresh_first", [True, False], ids=["fresh-first", "changed-first"])
def test_svc_30_a_fresh_statement_takes_the_place_of_one_with_a_changed_row(
    fresh_first: bool,
) -> None:
    """Document ids come from the files, so the order must not decide which of the two is read."""
    changed, fresh = statement_pdf(variant=Variant.TAMPERED, row=7), statement_pdf()
    pair = [fresh, changed] if fresh_first else [changed, fresh]
    rig = Rig([bank("DOC-A-001", pair[0]), bank("DOC-A-002", pair[1])])
    report = rig.run()
    assert not [i for i in report.quality if i.code == "BALANCE_BREAK"]
    (stored,) = rig.store.statements.values()
    assert stored.transactions[7].amount_paise == A.transactions[7].amount_paise
    # the changed one is refused and named, never dropped quietly
    assert {(p.parse_status, p.error_code) for p in report.documents} == {
        ("PARSED", None),
        ("FAILED", "E-ING-012"),
    }


@pytest.mark.parametrize("ids", [("DOC-A-001", "DOC-A-002"), ("DOC-A-002", "DOC-A-001")])
def test_svc_31_of_two_changed_statements_the_one_sent_last_is_read(ids: tuple[str, str]) -> None:
    """A document id holds the random case number. It must not decide whether a new statement counts."""
    old, new = (statement_pdf(variant=Variant.TAMPERED, row=r) for r in (7, 9))
    assert old != new
    report = Rig([bank(ids[0], old), bank(ids[1], new)]).run()
    assert {p.doc_id: p.parse_status for p in report.documents}[ids[1]] != "FAILED"
    assert {p.doc_id: p.error_code for p in report.documents}[ids[0]] == "E-ING-012"


@pytest.mark.parametrize("ids", [("DOC-A-001", "DOC-A-002"), ("DOC-A-002", "DOC-A-001")])
def test_svc_32_of_two_sound_statements_the_one_sent_first_stays(ids: tuple[str, str]) -> None:
    """Decision 61: the second statement for the same period is refused. "Second" is the upload, never the id."""
    report = Rig(
        [bank(ids[0], statement_pdf()), bank(ids[1], statement_pdf() + b"\n% printed again\n")]
    ).run()
    assert {p.doc_id: p.parse_status for p in report.documents}[ids[0]] != "FAILED"
    assert {p.doc_id: p.error_code for p in report.documents}[ids[1]] == "E-ING-012"


def test_svc_33_a_statement_whose_figures_stop_adding_up_is_refused_naming_page_and_row() -> None:
    """H3, benchmark case C2: one debit row deleted. The issue carries the catalogue code and where, never text."""
    from benchmarks.independent import documents as benchmark

    pdf = next(p.pdf for p in benchmark.case_c2().papers if p.slot == "BANK_STATEMENT")
    rig = Rig([bank("DOC-C2-001", pdf)])
    report = rig.run()
    (profile,) = report.documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-009")
    (issue,) = [i for i in report.quality if i.code == "EXTRACTION_FAILED"]
    assert issue.params == {"stage": "TEXT", "error_code": "E-ING-009", "page": 3, "row": 2}
    assert rig.store.statements == {}  # still not used: nothing of the statement is stored


def test_svc_34_a_refusal_without_a_place_carries_no_page_or_row() -> None:
    from benchmarks.independent import documents as benchmark

    pdf = next(p.pdf for p in benchmark.case_s1().papers if p.slot == "BANK_STATEMENT")
    rig = Rig([bank("DOC-S1-001", pdf)])
    (issue,) = [i for i in rig.run().quality if i.code == "EXTRACTION_FAILED"]
    assert issue.params == {"stage": "TEXT", "error_code": "E-ING-004"}


def test_svc_35_a_statement_missing_its_last_page_is_used_with_a_page_finding_on_the_pages() -> (
    None
):
    """H4: "Page 1..4 of 5" with no page 5. Nothing is filled in; the issue cites the page where the run stops."""
    from tests.ingestion.parsers.test_bank_pages import _count, _pages, _s4

    from saakshya.ingestion import evidence_builder as eb

    full = _s4("L1")
    pdf = _pages(full, range(_count(full) - 1))
    rig = Rig([bank("DOC-H4-001", pdf)])
    report = rig.run()
    (profile,) = report.documents
    assert profile.parse_status == "PARSED"
    (issue,) = [i for i in report.quality if i.code == "PAGE_SEQUENCE"]
    assert issue.params == {"issue": "MISSING", "printed_numbers": "1, 2, 3, 4 of 5"}
    assert issue.ev_ids == (eb.page_ev_id(hashlib.sha256(pdf).hexdigest(), 4),)
    assert len(rig.store.statements) == 1


def test_svc_36_a_statement_of_pictures_is_refused_and_nothing_of_it_is_stored() -> None:
    from tests.ingestion.parsers.test_bank_pages import _lab, _pictures

    rig = Rig([bank("DOC-H4-002", _pictures(_lab()))])
    report = rig.run()
    (profile,) = report.documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-011")
    (issue,) = [i for i in report.quality if i.code == "EXTRACTION_FAILED"]
    assert issue.params == {"stage": "TEXT", "error_code": "E-ING-011"}
    assert rig.store.statements == {}
