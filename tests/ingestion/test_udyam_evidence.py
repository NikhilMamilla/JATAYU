"""T-UDE-01..: a parsed Udyam report -> `UdyamRecord` with one kind-F evidence id per printed field (W3-RS-07).

This is the real-path half of "the parsed record gives the same facts as the seeded one": the values equal the
fixture's and `pan`, `enterprise_class` and `nic_code` each cite the line they were printed on."""

from __future__ import annotations

import hashlib

import pytest
from synthetic.renderers.udyam import Variant, render_udyam
from synthetic.scenarios.circular import build_scenario_b
from synthetic.scenarios.clean import build_scenario_a
from synthetic.scenarios.hidden_instruction import build_scenario_c

from saakshya.contracts.ids import parse_ev_id
from saakshya.contracts.parsed import UdyamRecord
from saakshya.ingestion import udyam_evidence as ue
from saakshya.ingestion.parsers.udyam.parse import parse_udyam
from saakshya.ingestion.parsers.udyam.report import UDYAM_FIELDS, UdyamReport
from saakshya.ingestion.udyam_evidence import UdyamIdentity, to_udyam_record

pytestmark = pytest.mark.unit

ALL = [
    (n, r)
    for n, build in (("A", build_scenario_a), ("B", build_scenario_b), ("C", build_scenario_c))
    for r in build(1)[0].udyam_records
]
IDS = [f"{n}-{r.doc_id}" for n, r in ALL]
A = ALL[0][1]
FULL = A.model_copy(update={"nic_code": "10712"})


def converted(record: UdyamRecord, pdf: bytes | None = None) -> tuple[ue.UdyamConversion, str]:
    data = pdf if pdf is not None else render_udyam(record).pdf
    report = parse_udyam(data).udyam
    assert report is not None
    sha = hashlib.sha256(data).hexdigest()
    identity = UdyamIdentity(case_id=record.case_id, doc_id=record.doc_id, doc_sha256=sha, run_no=1)
    return to_udyam_record(report, identity), sha


@pytest.mark.parametrize(("name", "record"), ALL, ids=IDS)
def test_ude_01_the_converted_record_equals_the_seeded_fixture(
    name: str, record: UdyamRecord
) -> None:
    result, sha = converted(record)
    assert result.ok and result.record is not None and result.error_code is None
    got = result.record
    assert got.model_dump(exclude={"field_ev_ids"}) == record.model_dump(exclude={"field_ev_ids"})
    filled = {n for n in UDYAM_FIELDS if getattr(record, n) is not None}
    assert set(got.field_ev_ids) == filled
    for ev_id in got.field_ev_ids.values():
        parsed = parse_ev_id(ev_id)
        assert (parsed.doc_short, parsed.kind, parsed.page) == (sha[:6].upper(), "F", 1)


def test_ude_02_pan_class_and_nic_code_each_cite_their_printed_line() -> None:
    rendered = render_udyam(FULL)
    result, _ = converted(FULL, rendered.pdf)
    assert result.record is not None
    ids = result.record.field_ev_ids
    for field in ("pan", "enterprise_class", "nic_code"):
        line = next(p for p in rendered.printed if p.field == field)
        assert parse_ev_id(ids[field]).row == line.ordinal
    assert len(set(ids.values())) == len(ids) == len(UDYAM_FIELDS)


def test_ude_03_every_cited_id_is_an_evidence_row_with_the_printed_text() -> None:
    rendered = render_udyam(FULL)
    result, _ = converted(FULL, rendered.pdf)
    assert result.record is not None
    rows = {e.ev_id: e for e in result.evidence}
    assert len(rows) == len(result.evidence)  # unique
    assert [e.kind for e in result.evidence] == ["P"] + ["F"] * len(UDYAM_FIELDS)
    text = {p.field: p.text for p in rendered.printed}
    for field, ev_id in result.record.field_ev_ids.items():
        row = rows[ev_id]
        assert (row.page, row.row, row.text_excerpt) == (1, parse_ev_id(ev_id).row, text[field])
        assert (row.case_id, row.doc_id, row.created_run_no) == (FULL.case_id, FULL.doc_id, 1)


def test_ude_04_a_refused_value_stays_none_and_has_no_id() -> None:
    result, _ = converted(
        FULL, render_udyam(FULL, Variant.ALTERED, field="pan", text="syncs1234x").pdf
    )
    assert result.record is not None
    assert result.record.pan is None and "pan" not in result.record.field_ev_ids
    assert result.record.nic_code == "10712"


@pytest.mark.parametrize(
    "identity",
    [
        UdyamIdentity(case_id="CASE-1", doc_id="DOC-1", doc_sha256="not-a-hash", run_no=1),
        UdyamIdentity(case_id="bad id!", doc_id="DOC-1", doc_sha256="a" * 64, run_no=1),
    ],
)
def test_ude_05_what_the_contract_refuses_is_a_fixed_refusal_never_a_raise(
    identity: UdyamIdentity,
) -> None:
    report = parse_udyam(render_udyam(FULL).pdf).udyam
    assert isinstance(report, UdyamReport)
    result = to_udyam_record(report, identity)
    assert not result.ok
    assert (result.record, result.evidence) == (None, ())
    assert (result.error_code, result.detail) == (ue.FIELD_INVALID_CODE, ue.DETAIL_CONTRACT_REFUSED)
