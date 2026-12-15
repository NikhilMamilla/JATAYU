"""T-GEV-01..: a GSTR-3B report becomes the contract `GstReturn` and its `Evidence` (W3-SW-01,
PARSER_GUIDE section 2 steps 5 and 6), checked against Nikhil's canonical fixtures. Also the strict
report model (T-GRP).

All data is synthetic, rendered by the same author as the parser.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError
from synthetic.renderers.bank_statement import render_bank_statement
from synthetic.renderers.gst_return import AMOUNT_FIELDS, Variant, render_gst_return
from synthetic.scenarios.circular import build_scenario_b
from synthetic.scenarios.clean import build_scenario_a
from synthetic.scenarios.hidden_instruction import build_scenario_c

from saakshya.contracts.enums import DocType
from saakshya.contracts.ids import parse_ev_id
from saakshya.contracts.parsed import GstReturn
from saakshya.ingestion.child.results import (
    FileCheckReport,
    GstIngestReport,
    GstParseReport,
    GstReturnReport,
)
from saakshya.ingestion.gst_evidence import (
    DETAIL_CONTRACT_REFUSED,
    DETAIL_NO_FREQUENCY,
    DETAIL_NO_PERIOD,
    DETAIL_NO_TAXABLE,
    GstIdentity,
    to_gst_return,
)
from saakshya.ingestion.parsers.gst.report import gst3b_parse_report

pytestmark = pytest.mark.unit

CASE_ID = "SYN-CASE-TEST-0001"


def _cases() -> list[tuple[str, GstReturn, str, str]]:
    out = []
    for name, build in (("A", build_scenario_a), ("B", build_scenario_b), ("C", build_scenario_c)):
        bundle, _ = build(1)
        documents = [d for d in bundle.documents if d.doc_type == DocType.GST_RETURN_3B]
        for gst, document in zip(bundle.gst_returns, documents, strict=True):
            out.append((name, gst, document.sha256, document.doc_id))
    return out


CASES = _cases()
_, B, SHA, DOC_ID = CASES[1]
FULL = B.model_copy(
    update={
        "zero_rated_paise": 1_234_500,
        "nil_exempt_paise": 50_000,
        "non_gst_paise": 700,
        "igst_paise": 3_000_000,
        "cess_paise": 12_345,
        "filed_on": date(2025, 7, 20),
    }
)
ALL = [*CASES, ("B-full", FULL, SHA, DOC_ID)]
ALL_IDS = [n for n, *_ in ALL]


def identity(
    gst: GstReturn = B, sha: str = SHA, doc_id: str = DOC_ID, case_id: str = CASE_ID
) -> GstIdentity:
    return GstIdentity(
        case_id=case_id, doc_id=doc_id, doc_sha256=sha, run_no=1, gstin_hash=gst.gstin_hash
    )


def report_for(gst: GstReturn, **render: Any) -> GstReturnReport:
    parse = gst3b_parse_report(render_gst_return(gst, **render).pdf, max_pages=20)
    assert parse.gst_return is not None, parse.failure_code
    return parse.gst_return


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


@pytest.mark.parametrize(("name", "gst", "sha", "doc_id"), ALL, ids=ALL_IDS)
def test_gev_01_the_converted_model_equals_the_fixture_in_every_value(
    name: str, gst: GstReturn, sha: str, doc_id: str
) -> None:
    conversion = to_gst_return(report_for(gst), identity(gst, sha, doc_id))
    assert conversion.ok and conversion.error_code is None and conversion.gst_return is not None
    got = conversion.gst_return
    assert got.model_copy(update={"field_ev_ids": {}}) == gst.model_copy(
        update={"field_ev_ids": {}}
    )
    assert got.gstin_hash == gst.gstin_hash  # passed through, never computed


@pytest.mark.parametrize(("name", "gst", "sha", "doc_id"), ALL, ids=ALL_IDS)
def test_gev_02_evidence_follows_the_contract_id_rules(
    name: str, gst: GstReturn, sha: str, doc_id: str
) -> None:
    report = report_for(gst)
    conversion = to_gst_return(report, identity(gst, sha, doc_id))
    assert conversion.gst_return is not None
    pages = [e for e in conversion.evidence if e.kind == "P"]
    fields = [e for e in conversion.evidence if e.kind == "F"]
    assert len(pages) + len(fields) == len(conversion.evidence)
    assert [e.page for e in pages] == list(range(1, report.page_count + 1))
    assert all(e.row == 0 for e in pages)
    assert tuple(e.ev_id for e in pages) == conversion.page_ev_ids
    field_ids = conversion.gst_return.field_ev_ids
    assert sorted(field_ids.values()) == sorted(e.ev_id for e in fields)
    assert set(field_ids) == {p.field for p in report.positions}
    for evidence in fields:
        parsed = parse_ev_id(evidence.ev_id)
        assert (parsed.kind, parsed.page, parsed.row) == ("F", evidence.page, evidence.row)
        assert parsed.row >= 1 and parsed.doc_short == sha[:6].upper()
    assert len({e.ev_id for e in conversion.evidence}) == len(conversion.evidence)
    assert {e.case_id for e in conversion.evidence} == {CASE_ID}
    assert {e.doc_id for e in conversion.evidence} == {doc_id}


def test_gev_03_every_set_contract_value_has_its_own_field_evidence() -> None:
    conversion = to_gst_return(report_for(FULL), identity())
    assert conversion.gst_return is not None
    assert set(conversion.gst_return.field_ev_ids) == {
        "period",
        "filing_frequency",
        "filing_status",
        "filed_on",
        *AMOUNT_FIELDS,
    }


@pytest.mark.parametrize("status", ["NOT_FILED", "UNKNOWN"])
def test_gev_04_the_filing_status_converts_and_unknown_has_no_evidence(status: str) -> None:
    conversion = to_gst_return(
        report_for(B.model_copy(update={"filing_status": status})), identity()
    )
    assert conversion.gst_return is not None
    assert conversion.gst_return.filing_status == status
    assert ("filing_status" in conversion.gst_return.field_ev_ids) == (status == "NOT_FILED")


def test_gev_05_the_report_survives_the_json_round_trip_the_parent_does() -> None:
    parse = gst3b_parse_report(render_gst_return(FULL).pdf, max_pages=20)
    wire = GstIngestReport(check=ok_check(), parse=parse).model_dump_json()
    back = GstIngestReport.model_validate_json(wire)
    assert back.parse is not None and back.parse.gst_return is not None
    assert back.parse.gst_return == parse.gst_return
    assert to_gst_return(back.parse.gst_return, identity()) == to_gst_return(
        report_for(FULL), identity()
    )


@pytest.mark.parametrize("field", ["taxable_outward_paise", "cgst_paise", "zero_rated_paise"])
def test_gev_06_a_tampered_value_converts_as_printed_and_the_break_stays_in_the_report(
    field: str,
) -> None:
    report = report_for(FULL, variant=Variant.TAMPERED, field=field)
    assert report.breaks
    conversion = to_gst_return(report, identity())
    assert conversion.gst_return is not None
    assert getattr(conversion.gst_return, field) == getattr(FULL, field) + 1_000_000


def test_gev_07_a_deleted_outward_taxable_value_is_a_refusal_never_a_filled_value() -> None:
    report = report_for(FULL, variant=Variant.DELETED, field="taxable_outward_paise")
    assert {b.kind for b in report.breaks} == {"TAXABLE"}
    conversion = to_gst_return(report, identity())
    assert not conversion.ok and conversion.evidence == () and conversion.page_ev_ids == ()
    assert (conversion.error_code, conversion.detail) == ("E-ING-010", DETAIL_NO_TAXABLE)


@pytest.mark.parametrize("field", [f for f in AMOUNT_FIELDS if f != "taxable_outward_paise"])
def test_gev_08_a_deleted_optional_amount_stays_none(field: str) -> None:
    conversion = to_gst_return(report_for(FULL, variant=Variant.DELETED, field=field), identity())
    assert conversion.gst_return is not None
    assert getattr(conversion.gst_return, field) is None
    assert field not in conversion.gst_return.field_ev_ids


@pytest.mark.parametrize(
    ("update", "detail"),
    [
        ({"period_start": None}, DETAIL_NO_PERIOD),
        ({"period_end": None}, DETAIL_NO_PERIOD),
        ({"period_start": date(2025, 7, 1)}, DETAIL_NO_PERIOD),  # after the end
        ({"filing_frequency": None}, DETAIL_NO_FREQUENCY),
    ],
)
def test_gev_09_a_missing_or_impossible_header_value_is_a_refusal(
    update: dict[str, object], detail: str
) -> None:
    report = report_for(FULL).model_copy(update=update)
    conversion = to_gst_return(report, identity())
    assert (conversion.gst_return, conversion.error_code, conversion.detail) == (
        None,
        "E-ING-010",
        detail,
    )


@pytest.mark.parametrize(
    "bad",
    [
        identity(sha="not-a-sha"),
        identity(case_id="not a case id"),
        identity(doc_id=""),
        GstIdentity(
            case_id=CASE_ID, doc_id=DOC_ID, doc_sha256=SHA, run_no=1, gstin_hash="not-a-hash"
        ),
    ],
)
def test_gev_10_a_bad_identity_is_a_refusal_never_a_raise(bad: GstIdentity) -> None:
    conversion = to_gst_return(report_for(FULL), bad)
    assert (conversion.gst_return, conversion.detail) == (None, DETAIL_CONTRACT_REFUSED)


def test_gev_11_evidence_excerpts_are_fixed_text_never_document_text() -> None:
    conversion = to_gst_return(report_for(FULL), identity())
    for evidence in conversion.evidence:
        assert evidence.text_excerpt.startswith("GSTR-3B return ")
        assert "XXXXXXXXXXX" not in evidence.text_excerpt
    assert conversion.gst_return is not None
    assert "XXXXXXXXXXX" not in conversion.gst_return.model_dump_json()  # masked GSTIN not carried


# ----------------------------------------------------------------------------- report model


def _good_report() -> dict[str, Any]:
    return report_for(FULL).model_dump(mode="python")


@pytest.mark.parametrize(
    "change",
    [
        {"cgst_paise": -1},  # a return amount is never negative
        {"cgst_paise": 1.0},  # strict: no float
        {"stated_liability_paise": -1},
        {"gstin_masked": "27ABCDE1234F1Z5"},  # only a masked GSTIN may travel
        {"filing_status": "PENDING"},
        {"profile_id": "gst 3b"},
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
                {"field": "filed_on", "page": 1, "ordinal": 1},
            )
        },
        {"positions": ({"field": "period", "page": 2, "ordinal": 1},)},  # page_count is 1
        {"issues": ({"code": "E-NOT-REAL", "kind": "AMOUNT", "page": 1, "line": 1},)},
        {"breaks": ({"kind": "PROFIT", "stated_paise": 1, "computed_paise": 2},)},
    ],
)
def test_grp_01_the_report_refuses_what_the_child_must_not_send(change: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        GstReturnReport.model_validate({**_good_report(), **change})


@pytest.mark.parametrize(
    "fields",
    [
        {"gst_return": None, "failure_code": None, "failure_detail": None},
        {"gst_return": "GOOD", "failure_code": "E-ING-004", "failure_detail": "x"},
        {"gst_return": None, "failure_code": "E-NOT-REAL", "failure_detail": "x"},
    ],
)
def test_grp_02_a_parse_report_is_exactly_a_return_or_a_catalogued_failure(
    fields: dict[str, Any],
) -> None:
    if fields["gst_return"] == "GOOD":
        fields = {**fields, "gst_return": report_for(FULL)}
    with pytest.raises(ValidationError):
        GstParseReport.model_validate(fields)


def test_grp_03_the_parse_is_present_exactly_when_the_file_check_passed() -> None:
    parse = gst3b_parse_report(render_gst_return(B).pdf, max_pages=20)
    failed = ok_check().model_copy(update={"ok": False, "outcome": "NOT_PDF"})
    with pytest.raises(ValidationError):
        GstIngestReport(check=failed, parse=parse)
    with pytest.raises(ValidationError):
        GstIngestReport(check=ok_check(), parse=None)
    assert GstIngestReport(check=failed, parse=None).parse is None


def test_grp_04_a_document_of_another_layout_comes_back_as_a_failure_report() -> None:
    bundle, _ = build_scenario_a(1)
    data = render_bank_statement(bundle.bank_statements[0]).pdf
    parse = gst3b_parse_report(data, max_pages=20)
    assert parse.gst_return is None
    assert parse.failure_code == "E-ING-004" and parse.failure_detail


def test_grp_05_stated_totals_breaks_and_the_masked_gstin_reach_the_report() -> None:
    report = report_for(FULL, variant=Variant.TAMPERED, field="cgst_paise")
    assert {b.kind for b in report.breaks} == {"CGST", "LIABILITY"}
    assert report.stated_cgst_paise == FULL.cgst_paise
    assert report.stated_liability_paise == sum(
        getattr(FULL, f) for f in ("igst_paise", "cgst_paise", "sgst_paise", "cess_paise")
    )
    assert report.gstin_masked is not None and report.issues == ()
