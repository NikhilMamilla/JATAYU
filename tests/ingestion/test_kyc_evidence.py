"""T-KYE-01..: a parsed KYC report -> `KycPack` with one kind-F evidence id per printed field; the subject
comes from the caller (the officer's upload slot), never from the page."""

from __future__ import annotations

import hashlib

import pytest
from synthetic.renderers.kyc_pack import Variant, render_kyc_pack
from synthetic.scenarios.circular import build_scenario_b
from synthetic.scenarios.clean import build_scenario_a
from synthetic.scenarios.hidden_instruction import build_scenario_c

from saakshya.contracts.ids import parse_ev_id
from saakshya.contracts.parsed import KycPack
from saakshya.ingestion import kyc_evidence as ke
from saakshya.ingestion.kyc_evidence import KycIdentity, KycSubject, to_kyc_pack
from saakshya.ingestion.parsers.kyc.parse import parse_kyc
from saakshya.ingestion.parsers.kyc.report import KYC_FIELDS, KycReport

pytestmark = pytest.mark.unit

BUILDERS = (("A", build_scenario_a), ("B", build_scenario_b), ("C", build_scenario_c))
ALL = [(n, p) for n, build in BUILDERS for p in build(1)[0].kyc_packs]
IDS = [f"{n}-{i}" for i, (n, _) in enumerate(ALL)]
A = ALL[0][1]


def converted(
    pack: KycPack, pdf: bytes | None = None, subject: KycSubject = "APPLICANT"
) -> tuple[ke.KycConversion, str]:
    data = pdf if pdf is not None else render_kyc_pack(pack).pdf
    report = parse_kyc(data).kyc
    assert report is not None
    sha = hashlib.sha256(data).hexdigest()
    identity = KycIdentity(
        case_id="CASE-KYC-1", doc_id="CASE-KYC-1-DOC-KYC", doc_sha256=sha, run_no=1, subject=subject
    )
    return to_kyc_pack(report, identity), sha


@pytest.mark.parametrize(("name", "pack"), ALL, ids=IDS)
def test_kye_01_the_converted_pack_equals_the_seeded_fixture(name: str, pack: KycPack) -> None:
    result, sha = converted(pack)
    assert result.ok and result.pack is not None and result.error_code is None
    got = result.pack
    assert got.model_dump(exclude={"field_ev_ids"}) == pack.model_dump(exclude={"field_ev_ids"})
    assert set(got.field_ev_ids) == {n for n in KYC_FIELDS if getattr(pack, n) is not None}
    for ev_id in got.field_ev_ids.values():
        parsed = parse_ev_id(ev_id)
        assert (parsed.doc_short, parsed.kind, parsed.page) == (sha[:6].upper(), "F", 1)


@pytest.mark.parametrize("subject", ["APPLICANT", "GUARANTOR", "UNKNOWN"])
def test_kye_02_the_subject_is_the_caller_s_and_only_the_caller_s(subject: KycSubject) -> None:
    result, _ = converted(A, subject=subject)
    assert result.pack is not None and result.pack.subject == subject


def test_kye_03_every_cited_id_is_an_evidence_row_at_its_printed_line() -> None:
    full = A.model_copy(update={"gstin": "36SYNCS1234X1Z5"})
    rendered = render_kyc_pack(full)
    result, _ = converted(full, rendered.pdf)
    assert result.pack is not None
    rows = {e.ev_id: e for e in result.evidence}
    assert len(rows) == len(result.evidence) == 1 + len(KYC_FIELDS)
    truth = {p.field: (p.ordinal, p.text) for p in rendered.printed}
    for field, ev_id in result.pack.field_ev_ids.items():
        assert (rows[ev_id].row, rows[ev_id].text_excerpt) == truth[field]
    assert result.pack.related_persons == ()


def test_kye_04_a_refused_value_stays_none_and_has_no_id() -> None:
    result, _ = converted(
        A, render_kyc_pack(A, Variant.ALTERED, field="pan", text="syncs1234x").pdf
    )
    assert result.pack is not None
    assert result.pack.pan is None and "pan" not in result.pack.field_ev_ids


def test_kye_05_what_the_contract_refuses_is_a_fixed_refusal_never_a_raise() -> None:
    report = parse_kyc(render_kyc_pack(A).pdf).kyc
    assert isinstance(report, KycReport)
    bad = KycIdentity(
        case_id="C-1", doc_id="D-1", doc_sha256="not-a-hash", run_no=1, subject="APPLICANT"
    )
    result = to_kyc_pack(report, bad)
    assert not result.ok and (result.pack, result.evidence) == (None, ())
    assert (result.error_code, result.detail) == (ke.FIELD_INVALID_CODE, ke.DETAIL_CONTRACT_REFUSED)
