"""T-EVB-10..: a parsed statement report becomes the contract `BankStatement` and its `Evidence`
(W2-HK-06 part 2). Checked against Nikhil's canonical fixtures, which carry the same statements."""

from __future__ import annotations

from dataclasses import replace

import pytest
from pydantic import ValidationError
from synthetic.renderers.bank_statement import Variant, render_bank_statement
from synthetic.scenarios.circular import build_scenario_b
from synthetic.scenarios.clean import build_scenario_a
from synthetic.scenarios.hidden_instruction import build_scenario_c

from saakshya.contracts.ids import parse_ev_id
from saakshya.contracts.parsed import BankStatement
from saakshya.ingestion.bank_evidence import (
    StatementIdentity,
    normalise_narration,
    to_bank_statement,
)
from saakshya.ingestion.child.results import (
    BankParseReport,
    BreakReport,
    IssueReport,
    StatementReport,
)
from saakshya.ingestion.child.tasks import _statement_report
from saakshya.ingestion.normalize.balance import BreakKind
from saakshya.ingestion.parsers.bank import parse as parse_mod
from saakshya.ingestion.parsers.bank.parse import parse_bank_statement

pytestmark = pytest.mark.unit

BUILD = {"A": build_scenario_a, "B": build_scenario_b, "C": build_scenario_c}


def fixture_cases() -> list[tuple[str, BankStatement, str, str]]:
    out = []
    for name, build in BUILD.items():
        bundle, _ = build(1)
        by_short = {d.sha256[:6].upper(): d for d in bundle.documents}
        for statement in bundle.bank_statements:
            document = by_short[parse_ev_id(statement.doc_ev_id).doc_short]
            out.append((name, statement, document.sha256, document.doc_id))
    return out


CASES = fixture_cases()
IDS = [f"{n}-{s.statement_id}" for n, s, _, _ in CASES]


def report_for(statement: BankStatement, **render: object) -> StatementReport:
    result = parse_bank_statement(render_bank_statement(statement, **render).pdf)  # type: ignore[arg-type]
    assert result.statement is not None, result.failure
    return _statement_report(result.statement)


def identity_for(statement: BankStatement, sha: str, doc_id: str) -> StatementIdentity:
    return StatementIdentity(
        case_id="SYN-CASE-TEST-0001",
        doc_id=doc_id,
        doc_sha256=sha,
        run_no=1,
        account_holder_key=statement.account_holder_key,
        account_no_hash=statement.account_no_hash,
        holder_role=statement.holder_role,
        account_type=statement.account_type,
    )


@pytest.mark.parametrize(("name", "statement", "sha", "doc_id"), CASES, ids=IDS)
def test_evb_10_the_converted_statement_equals_the_fixture_statement(
    name: str, statement: BankStatement, sha: str, doc_id: str
) -> None:
    conversion = to_bank_statement(report_for(statement), identity_for(statement, sha, doc_id))
    assert conversion.ok and conversion.error_code is None and conversion.statement is not None
    got = conversion.statement
    assert got.statement_id == statement.statement_id
    assert got.doc_ev_id == statement.doc_ev_id  # the page-1 P id
    assert (got.period_start, got.period_end) == (statement.period_start, statement.period_end)
    assert got.opening_balance_paise == statement.opening_balance_paise
    assert got.closing_balance_paise == statement.closing_balance_paise
    assert got.layout_profile_id == "SYNTHETIC-BANK-ONE-L1"
    assert got.account_no_hash == statement.account_no_hash  # passed through, never computed
    assert got.account_no_masked is not None
    assert len(got.transactions) == len(statement.transactions)
    for mine, theirs in zip(got.transactions, statement.transactions, strict=True):
        assert (mine.seq, mine.txn_date, mine.direction, mine.amount_paise) == (
            theirs.seq,
            theirs.txn_date,
            theirs.direction,
            theirs.amount_paise,
        )
        assert mine.balance_after_paise == theirs.balance_after_paise
        assert mine.narration.replace(" ", "") == theirs.narration.replace(" ", "")
        assert mine.statement_id == statement.statement_id


@pytest.mark.parametrize(("name", "statement", "sha", "doc_id"), CASES, ids=IDS)
def test_evb_11_evidence_follows_the_contract_id_rules(
    name: str, statement: BankStatement, sha: str, doc_id: str
) -> None:
    report = report_for(statement)
    conversion = to_bank_statement(report, identity_for(statement, sha, doc_id))
    assert conversion.statement is not None
    pages = [e for e in conversion.evidence if e.kind == "P"]
    rows = [e for e in conversion.evidence if e.kind == "T"]
    assert [e.page for e in pages] == list(range(1, report.page_count + 1))
    assert all(e.row == 0 for e in pages)
    assert len(rows) == len(statement.transactions) == len(conversion.row_ev_ids)
    for evidence, txn, ev_id in zip(
        rows, conversion.statement.transactions, conversion.row_ev_ids, strict=True
    ):
        assert evidence.ev_id == txn.ev_id == ev_id
        parsed = parse_ev_id(ev_id)
        assert (parsed.kind, parsed.page, parsed.row) == ("T", evidence.page, evidence.row)
        assert parsed.row >= 1  # 1-based, as the contract says (the fixtures use 0-based rows)
        assert parsed.doc_short == sha[:6].upper()
    assert len({e.ev_id for e in conversion.evidence}) == len(conversion.evidence)  # no duplicates
    assert {e.case_id for e in conversion.evidence} == {"SYN-CASE-TEST-0001"}


def test_evb_12_ordinals_restart_on_each_page_and_pages_have_their_own_ids() -> None:
    _, statement, sha, doc_id = CASES[0]
    many = tuple(
        statement.transactions[i % len(statement.transactions)].model_copy(update={"seq": i})
        for i in range(150)
    )
    long = statement.model_copy(update={"transactions": many})
    report = report_for(long)
    conversion = to_bank_statement(report, identity_for(statement, sha, doc_id))
    assert conversion.statement is not None and report.page_count > 1
    assert len([e for e in conversion.evidence if e.kind == "P"]) == report.page_count
    by_page: dict[int, list[int]] = {}
    for evidence in conversion.evidence:
        if evidence.kind == "T":
            by_page.setdefault(evidence.page, []).append(evidence.row)
    assert all(rows == list(range(1, len(rows) + 1)) for rows in by_page.values())


def test_evb_13_a_balance_break_is_kept_in_the_report_and_nothing_is_repaired() -> None:
    _, statement, sha, doc_id = CASES[0]
    report = report_for(statement, variant=Variant.TAMPERED, row=5)
    assert [(b.kind, b.index) for b in report.breaks if b.kind == "ROW"] == [("ROW", 5)]
    conversion = to_bank_statement(report, identity_for(statement, sha, doc_id))
    assert conversion.statement is not None
    printed = conversion.statement.transactions[5]
    assert printed.amount_paise == statement.transactions[5].amount_paise + 1_000_000  # as printed
    assert printed.balance_after_paise == statement.transactions[5].balance_after_paise


def test_evb_14_what_cannot_be_converted_is_refused_with_a_fixed_string() -> None:
    _, statement, sha, doc_id = CASES[0]
    identity = identity_for(statement, sha, doc_id)
    report = report_for(statement)
    cases = {
        "period": report.model_copy(update={"period_start": None}),
        "off page": report.model_copy(
            update={"page_count": 1, "rows": (report.rows[0].model_copy(update={"page": 2}),)}
        ),
        "negative balance on a current account": report.model_copy(update={"opening_paise": -5}),
    }
    for label, bad in cases.items():
        conversion = to_bank_statement(bad, identity)
        assert not conversion.ok, label
        assert conversion.error_code == "E-ING-010", label
        assert conversion.evidence == () and conversion.row_ev_ids == (), label
        assert statement.transactions[0].narration not in conversion.detail
    refused = to_bank_statement(report, replace(identity, account_no_hash="not-a-hash"))
    assert not refused.ok and refused.error_code == "E-ING-010"


def test_evb_15_an_overdraft_converts_on_an_od_account() -> None:
    _, statement, sha, doc_id = CASES[0]
    od = replace(identity_for(statement, sha, doc_id), account_type="OD")
    report = report_for(statement).model_copy(update={"opening_paise": -5})
    assert to_bank_statement(report, od).ok


def test_evb_16_narration_norm_is_upper_case_with_white_space_collapsed() -> None:
    assert normalise_narration("  neft   cr sales  inv ") == "NEFT CR SALES INV"
    assert normalise_narration("") == ""


def test_evb_17_a_reference_is_carried_as_the_instrument_ref() -> None:
    _, statement, sha, doc_id = CASES[0]
    report = report_for(statement)
    first = report.rows[0].model_copy(update={"ref": "SYNREF0001"})
    conversion = to_bank_statement(
        report.model_copy(update={"rows": (first, *report.rows[1:])}),
        identity_for(statement, sha, doc_id),
    )
    assert (
        conversion.statement is not None
        and conversion.statement.transactions[0].instrument_ref == "SYNREF0001"
    )


# ---- the report models the parent re-validates ------------------------------------------------------


def test_evb_20_the_break_and_issue_literals_match_the_parser() -> None:
    assert set(BreakReport.model_fields["kind"].annotation.__args__) == {k.value for k in BreakKind}  # type: ignore[union-attr]
    assert set(IssueReport.model_fields["kind"].annotation.__args__) == set(
        parse_mod.IssueKind.__args__
    )  # type: ignore[union-attr]


@pytest.mark.parametrize(
    "bad",
    [
        {
            "kind": "ROW",
            "index": None,
            "stated_paise": 1,
            "computed_paise": 2,
        },  # a row break needs an index
        {
            "kind": "CLOSING",
            "index": 3,
            "stated_paise": 1,
            "computed_paise": 2,
        },  # the others have none
        {"kind": "ROW", "index": -1, "stated_paise": 1, "computed_paise": 2},
        {"kind": "NOPE", "index": None, "stated_paise": 1, "computed_paise": 2},
        {"kind": "CLOSING", "index": None, "stated_paise": 10**16, "computed_paise": 2},
        {"kind": "CLOSING", "index": None, "stated_paise": "1", "computed_paise": 2},
    ],
)
def test_evb_21_a_bad_break_report_is_refused(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        BreakReport.model_validate(bad)


def test_evb_22_a_parse_report_is_exactly_a_statement_or_a_failure() -> None:
    with pytest.raises(ValidationError):
        BankParseReport(statement=None, failure_code=None, failure_detail=None)
    _, statement, _, _ = CASES[0]
    good = report_for(statement)
    with pytest.raises(ValidationError):
        BankParseReport(statement=good, failure_code="E-ING-004", failure_detail="both")
    with pytest.raises(ValidationError):
        BankParseReport(statement=None, failure_code="E-NOPE-999", failure_detail="x")
    assert (
        BankParseReport(
            statement=None, failure_code="E-ING-004", failure_detail="no table"
        ).statement
        is None
    )


def test_evb_23_an_ingest_report_has_a_parse_exactly_when_the_file_check_passed() -> None:
    from saakshya.ingestion.child.results import BankIngestReport, FileCheckReport

    failed_check = FileCheckReport(
        ok=False,
        outcome="NOT_PDF",
        error_code="E-UPL-002",
        sha256="a" * 64,
        size_bytes=3,
        page_count=None,
        encrypted=False,
        detail="file does not start with a PDF header",
    )
    parse = BankParseReport(statement=None, failure_code="E-ING-004", failure_detail="no table")
    with pytest.raises(ValidationError):
        BankIngestReport(check=failed_check, parse=parse)  # a parse after a failed check
    passed_check = failed_check.model_copy(
        update={"ok": True, "outcome": "OK", "error_code": None, "page_count": 1, "detail": "ok"}
    )
    with pytest.raises(ValidationError):
        BankIngestReport(check=passed_check, parse=None)  # a passed check with no parse
    assert BankIngestReport(check=failed_check, parse=None).parse is None
