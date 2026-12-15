"""T-FEV-01..: a financial-statements report becomes the contract `FinancialStatements` and its
`Evidence` (W3-SW-01, PARSER_GUIDE section 2 steps 5 and 6), checked against Nikhil's canonical
fixtures. Also the strict report model (T-FRP).

All data is synthetic, rendered by the same author as the parser.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError
from synthetic.renderers.bank_statement import render_bank_statement
from synthetic.renderers.financial_statements import Variant, render_financial_statements
from synthetic.scenarios.clean import build_scenario_a
from synthetic.scenarios.hidden_instruction import build_scenario_c

from saakshya.contracts.enums import DocType
from saakshya.contracts.ids import parse_ev_id
from saakshya.contracts.parsed import FinancialStatements
from saakshya.ingestion.child.results import (
    FileCheckReport,
    FinancialsIngestReport,
    FinancialsParseReport,
    FinancialsReport,
)
from saakshya.ingestion.financials_evidence import (
    DETAIL_CONTRACT_REFUSED,
    DETAIL_MISSING_LINE,
    DETAIL_NO_MONTHS,
    DETAIL_NO_PERIOD,
    FinancialsIdentity,
    to_financial_statements,
)
from saakshya.ingestion.parsers.financials.report import financials_parse_report

pytestmark = pytest.mark.unit

CASE_ID = "SYN-CASE-TEST-0001"


def _cases() -> list[tuple[str, FinancialStatements, str, str]]:
    out = []
    for name, build in (("A", build_scenario_a), ("C", build_scenario_c)):
        bundle, _ = build(1)
        (document,) = [d for d in bundle.documents if d.doc_type == DocType.FINANCIAL_STATEMENTS]
        out += [(name, fs, document.sha256, document.doc_id) for fs in bundle.financial_statements]
    return out


CASES = _cases()
NAME, A, SHA, DOC_ID = CASES[0]
FULL = A.model_copy(update={"total_borrowings_paise": 25_000_000_000, "audited": True})
LOSS = A.model_copy(update={"profit_after_tax_paise": -12_345_678})
ALL = [(n, fs, sha, doc) for n, fs, sha, doc in CASES] + [
    ("A-full", FULL, SHA, DOC_ID),
    ("A-loss", LOSS, SHA, DOC_ID),
]
ALL_IDS = [n for n, *_ in ALL]


def identity(sha: str = SHA, doc_id: str = DOC_ID, case_id: str = CASE_ID) -> FinancialsIdentity:
    return FinancialsIdentity(case_id=case_id, doc_id=doc_id, doc_sha256=sha, run_no=1)


def report_for(fs: FinancialStatements, **render: Any) -> FinancialsReport:
    parse = financials_parse_report(render_financial_statements(fs, **render).pdf, max_pages=20)
    assert parse.statements is not None, parse.failure_code
    return parse.statements


def ok_check() -> FileCheckReport:
    return FileCheckReport(
        ok=True,
        outcome="OK",
        error_code=None,
        sha256="0" * 64,
        size_bytes=100,
        page_count=1,
        encrypted=False,
        detail="ok",
    )


# ------------------------------------------------------------------------------- conversion


@pytest.mark.parametrize(("name", "fs", "sha", "doc_id"), ALL, ids=ALL_IDS)
def test_fev_01_the_converted_model_equals_the_fixture_in_every_value(
    name: str, fs: FinancialStatements, sha: str, doc_id: str
) -> None:
    conversion = to_financial_statements(report_for(fs), identity(sha, doc_id))
    assert conversion.ok and conversion.error_code is None and conversion.statements is not None
    got = conversion.statements
    assert got.model_copy(update={"field_ev_ids": {}}) == fs.model_copy(update={"field_ev_ids": {}})


@pytest.mark.parametrize(("name", "fs", "sha", "doc_id"), ALL, ids=ALL_IDS)
def test_fev_02_evidence_follows_the_contract_id_rules(
    name: str, fs: FinancialStatements, sha: str, doc_id: str
) -> None:
    report = report_for(fs)
    conversion = to_financial_statements(report, identity(sha, doc_id))
    assert conversion.statements is not None
    pages = [e for e in conversion.evidence if e.kind == "P"]
    fields = [e for e in conversion.evidence if e.kind == "F"]
    assert len(pages) + len(fields) == len(conversion.evidence)
    assert [e.page for e in pages] == list(range(1, report.page_count + 1))
    assert all(e.row == 0 for e in pages)
    assert tuple(e.ev_id for e in pages) == conversion.page_ev_ids
    field_ids = conversion.statements.field_ev_ids
    assert sorted(field_ids.values()) == sorted(e.ev_id for e in fields)
    assert set(field_ids) == {p.field for p in report.positions}
    for evidence in fields:
        parsed = parse_ev_id(evidence.ev_id)
        assert (parsed.kind, parsed.page, parsed.row) == ("F", evidence.page, evidence.row)
        assert parsed.row >= 1 and parsed.doc_short == sha[:6].upper()
    assert len({e.ev_id for e in conversion.evidence}) == len(conversion.evidence)
    assert {e.case_id for e in conversion.evidence} == {CASE_ID}
    assert {e.doc_id for e in conversion.evidence} == {doc_id}


def test_fev_03_every_set_contract_value_has_its_own_field_evidence() -> None:
    conversion = to_financial_statements(report_for(FULL), identity())
    assert conversion.statements is not None
    assert set(conversion.statements.field_ev_ids) == {
        "period",
        "months_in_period",
        "audited",
        "revenue_from_operations_paise",
        "depreciation_paise",
        "finance_cost_paise",
        "profit_after_tax_paise",
        "current_maturities_ltd_paise",
        "total_borrowings_paise",
    }


def test_fev_04_unstated_audit_status_stays_none_with_no_evidence() -> None:
    conversion = to_financial_statements(
        report_for(A.model_copy(update={"audited": None})), identity()
    )
    assert conversion.statements is not None
    assert conversion.statements.audited is None
    assert "audited" not in conversion.statements.field_ev_ids


def test_fev_05_the_report_survives_the_json_round_trip_the_parent_does() -> None:
    parse = financials_parse_report(render_financial_statements(FULL).pdf, max_pages=20)
    wire = FinancialsIngestReport(check=ok_check(), parse=parse).model_dump_json()
    back = FinancialsIngestReport.model_validate_json(wire)
    assert back.parse is not None and back.parse.statements is not None
    assert back.parse.statements == parse.statements
    first = to_financial_statements(back.parse.statements, identity())
    assert first.statements is not None
    assert first == to_financial_statements(report_for(FULL), identity())


@pytest.mark.parametrize(
    "field", ["revenue_from_operations_paise", "operating_expenses_paise", "profit_after_tax_paise"]
)
def test_fev_06_a_tampered_line_converts_as_printed_and_the_break_stays_in_the_report(
    field: str,
) -> None:
    report = report_for(FULL, variant=Variant.TAMPERED, field=field)
    assert [b.kind for b in report.breaks] == ["PROFIT"]
    conversion = to_financial_statements(report, identity())
    assert conversion.statements is not None
    if field != "operating_expenses_paise":  # not a contract field: nothing to compare
        assert getattr(conversion.statements, field) == getattr(FULL, field) + 1_000_000


@pytest.mark.parametrize(
    "field",
    [
        "revenue_from_operations_paise",
        "profit_after_tax_paise",
        "depreciation_paise",
        "finance_cost_paise",
    ],
)
def test_fev_07_a_deleted_required_line_is_a_refusal_never_a_filled_value(field: str) -> None:
    report = report_for(FULL, variant=Variant.DELETED, field=field)
    conversion = to_financial_statements(report, identity())
    assert not conversion.ok and conversion.evidence == () and conversion.page_ev_ids == ()
    assert (conversion.error_code, conversion.detail) == ("E-ING-010", DETAIL_MISSING_LINE)


@pytest.mark.parametrize("field", ["current_maturities_ltd_paise", "total_borrowings_paise"])
def test_fev_08_a_deleted_borrowings_line_stays_none(field: str) -> None:
    conversion = to_financial_statements(
        report_for(FULL, variant=Variant.DELETED, field=field), identity()
    )
    assert conversion.statements is not None
    assert getattr(conversion.statements, field) is None
    assert field not in conversion.statements.field_ev_ids


@pytest.mark.parametrize(
    ("update", "detail"),
    [
        ({"period_start": None}, DETAIL_NO_PERIOD),
        ({"period_end": None}, DETAIL_NO_PERIOD),
        ({"period_start": date(2026, 4, 1)}, DETAIL_NO_PERIOD),  # after the end
        ({"months_in_period": None}, DETAIL_NO_MONTHS),
    ],
)
def test_fev_09_a_missing_or_impossible_header_value_is_a_refusal(
    update: dict[str, object], detail: str
) -> None:
    report = report_for(FULL).model_copy(update=update)
    conversion = to_financial_statements(report, identity())
    assert (conversion.statements, conversion.error_code, conversion.detail) == (
        None,
        "E-ING-010",
        detail,
    )


@pytest.mark.parametrize(
    "bad", [identity(sha="not-a-sha"), identity(case_id="not a case id"), identity(doc_id="")]
)
def test_fev_10_a_bad_identity_is_a_refusal_never_a_raise(bad: FinancialsIdentity) -> None:
    conversion = to_financial_statements(report_for(FULL), bad)
    assert (conversion.statements, conversion.detail) == (None, DETAIL_CONTRACT_REFUSED)


def test_fev_11_evidence_excerpts_are_fixed_text_never_document_text() -> None:
    conversion = to_financial_statements(report_for(FULL), identity())
    for evidence in conversion.evidence:
        assert evidence.text_excerpt.startswith("Financial statements ")
        assert not any(ch.isdigit() for ch in evidence.text_excerpt.split(" page ")[0])


# ----------------------------------------------------------------------------- report model


def _good_report() -> dict[str, Any]:
    return report_for(FULL).model_dump(mode="python")


@pytest.mark.parametrize(
    "change",
    [
        {"revenue_from_operations_paise": -1},  # only the profit may be negative
        {"depreciation_paise": 1.0},  # strict: no float
        {"months_in_period": 13},
        {"profile_id": "fs f1"},
        {"surprise": 1},
        {"positions": ({"field": "not_a_field", "page": 1, "ordinal": 1},)},
        {
            "positions": (
                {"field": "period", "page": 1, "ordinal": 1},
                {"field": "period", "page": 1, "ordinal": 2},
            )
        },
        {
            "positions": (
                {"field": "period", "page": 1, "ordinal": 1},
                {"field": "audited", "page": 1, "ordinal": 1},
            )
        },
        {"positions": ({"field": "period", "page": 2, "ordinal": 1},)},  # page_count is 1
        {"issues": ({"code": "E-NOT-REAL", "kind": "AMOUNT", "page": 1, "line": 1},)},
        {"breaks": ({"kind": "TAXABLE", "stated_paise": 1, "computed_paise": 2},)},
    ],
)
def test_frp_01_the_report_refuses_what_the_child_must_not_send(change: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        FinancialsReport.model_validate({**_good_report(), **change})


@pytest.mark.parametrize(
    "fields",
    [
        {"statements": None, "failure_code": None, "failure_detail": None},
        {"statements": "GOOD", "failure_code": "E-ING-004", "failure_detail": "x"},
        {"statements": None, "failure_code": "E-NOT-REAL", "failure_detail": "x"},
    ],
)
def test_frp_02_a_parse_report_is_exactly_statements_or_a_catalogued_failure(
    fields: dict[str, Any],
) -> None:
    if fields["statements"] == "GOOD":
        fields = {**fields, "statements": report_for(FULL)}
    with pytest.raises(ValidationError):
        FinancialsParseReport.model_validate(fields)


def test_frp_03_the_parse_is_present_exactly_when_the_file_check_passed() -> None:
    parse = financials_parse_report(render_financial_statements(A).pdf, max_pages=20)
    failed = ok_check().model_copy(update={"ok": False, "outcome": "NOT_PDF"})
    with pytest.raises(ValidationError):
        FinancialsIngestReport(check=failed, parse=parse)
    with pytest.raises(ValidationError):
        FinancialsIngestReport(check=ok_check(), parse=None)
    assert FinancialsIngestReport(check=failed, parse=None).parse is None


def test_frp_04_a_document_of_another_layout_comes_back_as_a_failure_report() -> None:
    bundle, _ = build_scenario_a(1)
    data = render_bank_statement(bundle.bank_statements[0]).pdf
    parse = financials_parse_report(data, max_pages=20)
    assert parse.statements is None
    assert parse.failure_code == "E-ING-004" and parse.failure_detail


def test_frp_05_issues_and_breaks_reach_the_report() -> None:
    report = report_for(FULL, variant=Variant.TAMPERED, field="finance_cost_paise")
    assert [(b.kind, b.stated_paise - b.computed_paise) for b in report.breaks] == [
        ("PROFIT", 1_000_000)
    ]
    assert report.issues == ()
    assert report.operating_expenses_paise is not None
