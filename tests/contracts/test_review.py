"""Round-trip and invalid-example tests for review.py (CCR-004 item 4)."""

from __future__ import annotations

import pytest

from saakshya.contracts.cam import CamSentence, CamVersion
from saakshya.contracts.case import CaseRecord
from saakshya.contracts.enums import CaseStatus, ObjectionStatus
from saakshya.contracts.objections import Objection
from saakshya.contracts.proposal import LoanProposal
from saakshya.contracts.review import BlockingSummary, ReviewPacket, objection_blocks_approval
from saakshya.contracts.risk import RiskGrade

pytestmark = pytest.mark.unit

_CASE_ID = "11111111-1111-1111-1111-111111111111"
_HASH_P = "c" * 64
_HASH_C = "d" * 64


def _case_record(**overrides: object) -> CaseRecord:
    fields: dict[str, object] = {
        "case_id": _CASE_ID,
        "status": CaseStatus.AWAITING_APPROVAL,
        "case_version": 3,
        "current_run_no": 1,
        "created_at": "2026-12-01T10:00:00+00:00",
        "updated_at": "2026-12-02T10:00:00+00:00",
        "synthetic": True,
    }
    fields.update(overrides)
    return CaseRecord.model_validate(fields)


def _proposal(**overrides: object) -> LoanProposal:
    fields: dict[str, object] = {
        "proposal_id": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
        "case_id": _CASE_ID,
        "run_no": 1,
        "amount_paise": 1000000,
        "tenure_months": 12,
        "emi_paise": 90000,
        "rate_bps": 1200,
        "binding_constraint": "DSCR_CAPACITY",
        "risk_grade": RiskGrade.B,
        "sanctionable": True,
        "rounding_unit_paise": 1_00_000,
        "scenarios": (),
        "proposal_hash": _HASH_P,
    }
    fields.update(overrides)
    return LoanProposal.model_validate(fields)


def _cam_version(**overrides: object) -> CamVersion:
    sentence = CamSentence(
        sentence_id="eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee",
        section="FINANCIAL_ANALYSIS",
        claim_ids=("dddddddd-dddd-dddd-dddd-dddddddddddd",),
        template="T",
        rendered_text="x",
    )
    fields: dict[str, object] = {
        "cam_id": "cccccccc-cccc-cccc-cccc-cccccccccccc",
        "case_id": _CASE_ID,
        "run_no": 1,
        "version_no": 1,
        "sentences": (sentence,),
        "deleted_count": 0,
        "limitations": (),
        "cam_hash": _HASH_C,
    }
    fields.update(overrides)
    return CamVersion.model_validate(fields)


def _objection(status: ObjectionStatus, obj_id: str) -> Objection:
    answer: dict[str, object] = (
        {"answer_text": "ok", "answered_by": "officer-1", "answered_at": "2026-12-02T10:00:00Z"}
        if status == ObjectionStatus.CLEARED
        else {}
    )
    return Objection(
        objection_id=obj_id,
        code="AGENT_FAILED",
        severity="HIGH",
        blocker_class="OVERRIDABLE",
        owner_agent="fraud",
        raised_by="challenger",
        summary="x",
        status=status,
        ev_ids=(),
        **answer,
    )


def _llm_objection(status: ObjectionStatus, obj_id: str) -> Objection:
    return Objection(
        objection_id=obj_id,
        code="AGENT_FAILED",
        severity="LOW",
        blocker_class="OVERRIDABLE",
        owner_agent="fraud",
        raised_by="challenger",
        origin="LLM",
        basis="INFERRED",
        summary="x",
        status=status,
        ev_ids=(),
    )


@pytest.mark.parametrize(
    "status, origin, expected",
    [
        (ObjectionStatus.OPEN, "RULE", True),
        (ObjectionStatus.OPEN, "LLM", False),
        (ObjectionStatus.CLEARED, "RULE", False),
        (ObjectionStatus.SUPERSEDED, "RULE", False),
    ],
)
def test_objection_blocks_approval(status: ObjectionStatus, origin: str, expected: bool) -> None:
    build = _llm_objection if origin == "LLM" else _objection
    objection = build(status, "77777777-7777-7777-7777-777777777777")
    assert objection_blocks_approval(objection) is expected


def _packet(**overrides: object) -> ReviewPacket:
    open_obj = _objection(ObjectionStatus.OPEN, "77777777-7777-7777-7777-777777777777")
    fields: dict[str, object] = {
        "case": _case_record(),
        "proposal": _proposal(),
        "cam_version": _cam_version(),
        "objections": (open_obj,),
        "blocking": BlockingSummary(blocked=True, blocking_objection_ids=(open_obj.objection_id,)),
        "case_version": 3,
        "run_no": 1,
        "proposal_hash": _HASH_P,
        "cam_hash": _HASH_C,
    }
    fields.update(overrides)
    return ReviewPacket.model_validate(fields)


def test_review_packet_round_trip() -> None:
    original = _packet()
    restored = ReviewPacket.model_validate_json(original.model_dump_json())
    assert restored == original


def test_blocking_summary_requires_ids_when_blocked() -> None:
    with pytest.raises(ValueError):
        BlockingSummary(blocked=True, blocking_objection_ids=())


def test_blocking_summary_rejects_ids_when_not_blocked() -> None:
    with pytest.raises(ValueError):
        BlockingSummary(
            blocked=False, blocking_objection_ids=("77777777-7777-7777-7777-777777777777",)
        )


def test_case_version_mismatch_rejected() -> None:
    with pytest.raises(ValueError, match="case_version"):
        _packet(case_version=99)


def test_proposal_hash_mismatch_rejected() -> None:
    with pytest.raises(ValueError, match="proposal_hash"):
        _packet(proposal_hash="f" * 64)


def test_cam_hash_mismatch_rejected() -> None:
    with pytest.raises(ValueError, match="cam_hash"):
        _packet(cam_hash="f" * 64)


def test_run_no_mismatch_against_proposal_rejected() -> None:
    with pytest.raises(ValueError, match="run_no"):
        _packet(run_no=2)


def test_blocking_ids_must_match_open_objections() -> None:
    with pytest.raises(ValueError, match="objection_blocks_approval"):
        _packet(blocking=BlockingSummary(blocked=False, blocking_objection_ids=()))


def test_no_open_objections_means_not_blocked() -> None:
    cleared = _objection(ObjectionStatus.SUPERSEDED, "77777777-7777-7777-7777-777777777777")
    packet = _packet(
        objections=(cleared,), blocking=BlockingSummary(blocked=False, blocking_objection_ids=())
    )
    assert packet.blocking.blocked is False
