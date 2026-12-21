"""T-APE-01..: a parsed application report -> `LoanApplication` with one kind-F evidence id per printed field."""

from __future__ import annotations

import hashlib

import pytest
from synthetic.renderers.loan_application import Variant, render_loan_application
from synthetic.scenarios.circular import build_scenario_b
from synthetic.scenarios.clean import build_scenario_a
from synthetic.scenarios.hidden_instruction import build_scenario_c

from saakshya.contracts.ids import parse_ev_id
from saakshya.contracts.parsed import LoanApplication
from saakshya.ingestion import application_evidence as ae
from saakshya.ingestion.application_evidence import ApplicationIdentity, to_loan_application
from saakshya.ingestion.parsers.application.parse import parse_application
from saakshya.ingestion.parsers.application.report import APPLICATION_FIELDS, ApplicationReport

pytestmark = pytest.mark.unit

ALL = [
    (n, a)
    for n, build in (("A", build_scenario_a), ("B", build_scenario_b), ("C", build_scenario_c))
    for a in build(1)[0].loan_applications
]
IDS = [f"{n}-{a.doc_id}" for n, a in ALL]
A = ALL[0][1]


def converted(
    application: LoanApplication, pdf: bytes | None = None
) -> tuple[ae.ApplicationConversion, str]:
    data = pdf if pdf is not None else render_loan_application(application).pdf
    report = parse_application(data).application
    assert report is not None
    sha = hashlib.sha256(data).hexdigest()
    identity = ApplicationIdentity(
        case_id=application.case_id, doc_id=application.doc_id, doc_sha256=sha, run_no=1
    )
    return to_loan_application(report, identity), sha


@pytest.mark.parametrize(("name", "application"), ALL, ids=IDS)
def test_ape_01_the_converted_application_equals_the_seeded_fixture(
    name: str, application: LoanApplication
) -> None:
    result, sha = converted(application)
    assert result.ok and result.application is not None and result.error_code is None
    got = result.application
    assert got.model_dump(exclude={"field_ev_ids"}) == application.model_dump(
        exclude={"field_ev_ids"}
    )
    assert set(got.field_ev_ids) == {
        n for n in APPLICATION_FIELDS if getattr(application, n) is not None
    }
    for ev_id in got.field_ev_ids.values():
        parsed = parse_ev_id(ev_id)
        assert (parsed.doc_short, parsed.kind, parsed.page) == (sha[:6].upper(), "F", 1)


def test_ape_02_every_cited_id_is_an_evidence_row_at_its_printed_line() -> None:
    rendered = render_loan_application(A)
    result, _ = converted(A, rendered.pdf)
    assert result.application is not None
    rows = {e.ev_id: e for e in result.evidence}
    assert len(rows) == len(result.evidence) == 1 + len(APPLICATION_FIELDS)
    truth = {p.field: (p.ordinal, p.text) for p in rendered.printed}
    for field, ev_id in result.application.field_ev_ids.items():
        assert (rows[ev_id].row, rows[ev_id].text_excerpt) == truth[field]


@pytest.mark.parametrize("field", ["requested_amount_paise", "tenure_months", "purpose"])
def test_ape_03_a_missing_required_field_is_a_refusal_never_a_default(field: str) -> None:
    result, _ = converted(A, render_loan_application(A, Variant.DELETED, field=field).pdf)
    assert not result.ok and (result.application, result.evidence) == (None, ())
    assert (result.error_code, result.detail) == (ae.FIELD_INVALID_CODE, ae.DETAIL_REQUIRED_MISSING)


def test_ape_04_without_a_printed_pan_there_is_no_identifier() -> None:
    result, _ = converted(A, render_loan_application(A, Variant.DELETED, field="pan").pdf)
    assert result.application is not None
    assert result.application.pan is None and result.application.applicant_identifiers == ()


def test_ape_05_what_the_contract_refuses_is_a_fixed_refusal_never_a_raise() -> None:
    report = parse_application(render_loan_application(A).pdf).application
    assert isinstance(report, ApplicationReport)
    bad = ApplicationIdentity(case_id="C-1", doc_id="D-1", doc_sha256="not-a-hash", run_no=1)
    result = to_loan_application(report, bad)
    assert not result.ok
    assert (result.error_code, result.detail) == (ae.FIELD_INVALID_CODE, ae.DETAIL_CONTRACT_REFUSED)
