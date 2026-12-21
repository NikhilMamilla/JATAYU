"""T-BUE-01..: a parsed bureau summary -> `BureauReport` with one kind-F evidence id per printed field."""

from __future__ import annotations

import hashlib

import pytest
from synthetic.renderers.bureau_report import Variant, render_bureau_report
from synthetic.scenarios.circular import build_scenario_b
from synthetic.scenarios.clean import build_scenario_a
from synthetic.scenarios.hidden_instruction import build_scenario_c

from saakshya.contracts.ids import parse_ev_id
from saakshya.contracts.parsed import BureauReport
from saakshya.ingestion import bureau_evidence as be
from saakshya.ingestion.bureau_evidence import BureauIdentity, to_bureau_report
from saakshya.ingestion.parsers.bureau.parse import parse_bureau_report
from saakshya.ingestion.parsers.bureau.report import BUREAU_FIELDS, BureauSummaryReport

pytestmark = pytest.mark.unit

ALL = [
    (n, r)
    for n, build in (("A", build_scenario_a), ("B", build_scenario_b), ("C", build_scenario_c))
    for r in build(1)[0].bureau_reports
]
IDS = [f"{n}-{r.doc_id}" for n, r in ALL]
A = ALL[0][1]


def converted(report: BureauReport, pdf: bytes | None = None) -> tuple[be.BureauConversion, str]:
    data = pdf if pdf is not None else render_bureau_report(report).pdf
    summary = parse_bureau_report(data).bureau
    assert summary is not None
    sha = hashlib.sha256(data).hexdigest()
    identity = BureauIdentity(
        case_id=report.case_id, doc_id=report.doc_id, doc_sha256=sha, run_no=1
    )
    return to_bureau_report(summary, identity), sha


@pytest.mark.parametrize(("name", "report"), ALL, ids=IDS)
def test_bue_01_the_converted_report_equals_the_seeded_fixture(
    name: str, report: BureauReport
) -> None:
    result, sha = converted(report)
    assert result.ok and result.report is not None and result.error_code is None
    got = result.report
    assert got.model_dump(exclude={"field_ev_ids"}) == report.model_dump(exclude={"field_ev_ids"})
    printed = {n for n in BUREAU_FIELDS if getattr(report, n) not in (None, "UNKNOWN")}
    assert set(got.field_ev_ids) == printed
    for ev_id in got.field_ev_ids.values():
        parsed = parse_ev_id(ev_id)
        assert (parsed.doc_short, parsed.kind, parsed.page) == (sha[:6].upper(), "F", 1)


def test_bue_02_every_cited_id_is_an_evidence_row_at_its_printed_line() -> None:
    rendered = render_bureau_report(A, account_rows=4)
    result, _ = converted(A, rendered.pdf)
    assert result.report is not None
    rows = {e.ev_id: e for e in result.evidence}
    assert len(rows) == len(result.evidence)
    assert [e.kind for e in result.evidence] == ["P"] + ["F"] * len(result.report.field_ev_ids)
    truth = {p.field: (p.ordinal, p.text) for p in rendered.printed}
    for field, ev_id in result.report.field_ev_ids.items():
        row = rows[ev_id]
        assert (row.row, row.text_excerpt) == truth[field]
        assert (row.case_id, row.doc_id, row.created_run_no) == (A.case_id, A.doc_id, 1)


def test_bue_03_a_score_that_is_not_printed_stays_none_no_history_never_invented() -> None:
    result, _ = converted(A, render_bureau_report(A, Variant.DELETED, field="bureau_score").pdf)
    assert result.report is not None
    assert result.report.bureau_score is None
    assert "bureau_score" not in result.report.field_ev_ids


@pytest.mark.parametrize(
    "identity",
    [
        BureauIdentity(case_id="CASE-1", doc_id="DOC-1", doc_sha256="not-a-hash", run_no=1),
        BureauIdentity(case_id="bad id!", doc_id="DOC-1", doc_sha256="a" * 64, run_no=1),
    ],
)
def test_bue_04_what_the_contract_refuses_is_a_fixed_refusal_never_a_raise(
    identity: BureauIdentity,
) -> None:
    summary = parse_bureau_report(render_bureau_report(A).pdf).bureau
    assert isinstance(summary, BureauSummaryReport)
    result = to_bureau_report(summary, identity)
    assert not result.ok
    assert (result.report, result.evidence) == (None, ())
    assert (result.error_code, result.detail) == (be.FIELD_INVALID_CODE, be.DETAIL_CONTRACT_REFUSED)
