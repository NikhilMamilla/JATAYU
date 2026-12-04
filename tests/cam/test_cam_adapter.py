"""T-CAD-01..: building contract `CamSentence` and `CamVersion`."""

from __future__ import annotations

import re

import pytest
from pydantic import ValidationError

from saakshya.agents.cam_writer.contract_adapter import (
    build_cam_version,
    build_sentence,
    sentence_id,
)
from saakshya.contracts.cam import compute_cam_hash

pytestmark = pytest.mark.unit

EV = "ev:AAAAAA:T:p001:r001"
CLAIM = "CLM-0123456789abcdef"


def _sentence(**over: object):
    args: dict[str, object] = {
        "case_id": "CASE-AAA001",
        "run_no": 1,
        "section": "cash_flow",
        "claim_ids": (CLAIM,),
        "template": "Average balance is {{ABB}}.",
        "rendered_text": "Average balance is Rs 2,50,000.",
        "ev_ids": (EV,),
    }
    args.update(over)
    return build_sentence(**args)  # type: ignore[arg-type]


def test_t_cad_01_sentence_fields_are_copied() -> None:
    s = _sentence()
    assert s.section == "cash_flow"
    assert s.claim_ids == (CLAIM,)
    assert s.template == "Average balance is {{ABB}}."
    assert s.rendered_text == "Average balance is Rs 2,50,000."
    assert s.ev_ids == (EV,)
    assert re.match(r"^SENT-[0-9a-f]{16}$", s.sentence_id)


def test_t_cad_02_sentence_id_is_deterministic_and_depends_on_section_and_template() -> None:
    assert _sentence().sentence_id == _sentence().sentence_id
    assert _sentence().sentence_id != _sentence(section="policy").sentence_id
    assert _sentence().sentence_id != _sentence(template="Other {{ABB}}.").sentence_id
    assert sentence_id("CASE-AAA001", 1, "a", "t") != sentence_id("CASE-AAA001", 2, "a", "t")


def test_t_cad_03_a_sentence_needs_at_least_one_claim() -> None:
    with pytest.raises(ValidationError):
        _sentence(claim_ids=())


def test_t_cad_04_version_hash_is_the_contract_hash() -> None:
    v = build_cam_version(
        case_id="CASE-AAA001",
        run_no=1,
        version_no=1,
        sentences=(_sentence(),),
        deleted_count=2,
        total_candidate_sentences=3,
        limitations=("Synthetic data.",),
    )
    assert v.cam_hash == compute_cam_hash(v)
    assert v.deleted_count == 2 and v.limitations == ("Synthetic data.",)
    assert v.version_no == 1 and len(v.sentences) == 1
    assert re.match(r"^CAM-[0-9a-f]{16}$", v.cam_id)


def test_t_cad_05_new_version_number_gives_new_id_and_hash() -> None:
    kwargs = {
        "case_id": "CASE-AAA001",
        "run_no": 1,
        "sentences": (_sentence(),),
        "deleted_count": 0,
    }
    v1 = build_cam_version(version_no=1, **kwargs)  # type: ignore[arg-type]
    v2 = build_cam_version(version_no=2, **kwargs)  # type: ignore[arg-type]
    assert v1.cam_id != v2.cam_id and v1.cam_hash != v2.cam_hash
    assert v1.cam_hash == build_cam_version(version_no=1, **kwargs).cam_hash  # type: ignore[arg-type]


def test_t_cad_06_negative_deleted_count_is_rejected() -> None:
    with pytest.raises(ValidationError):
        build_cam_version(
            case_id="CASE-AAA001", run_no=1, version_no=1, sentences=(), deleted_count=-1
        )
