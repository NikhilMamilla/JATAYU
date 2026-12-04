"""Round-trip and invalid-example tests for objections.py."""

from __future__ import annotations

import pytest

from saakshya.contracts.enums import AgentName, BlockerClass, ObjectionStatus
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.objections import Objection

pytestmark = pytest.mark.unit

_OBJECTION_ID = "77777777-7777-7777-7777-777777777777"
_EV_ID = make_ev_id("a" * 64, "T", 0, 0)


def _objection(**overrides: object) -> Objection:
    fields: dict[str, object] = {
        "objection_id": _OBJECTION_ID,
        "code": "GST_BANK_MISMATCH",
        "severity": "HIGH",
        "blocker_class": BlockerClass.OVERRIDABLE,
        "owner_agent": AgentName.FRAUD,
        "raised_by": AgentName.CHALLENGER,
        "summary": "GST turnover and bank credits disagree beyond tolerance.",
        "status": ObjectionStatus.OPEN,
        "ev_ids": (_EV_ID,),
    }
    fields.update(overrides)
    return Objection.model_validate(fields)


def test_objection_round_trip() -> None:
    original = _objection()
    restored = Objection.model_validate_json(original.model_dump_json())
    assert restored == original


def test_objection_rejects_missing_ev_ids_for_non_structural_code() -> None:
    with pytest.raises(ValueError):
        _objection(ev_ids=())


def test_objection_allows_missing_ev_ids_for_structural_code() -> None:
    o = _objection(code="AGENT_FAILED", ev_ids=())
    assert o.ev_ids == ()


def test_hard_objection_cannot_be_cleared() -> None:
    with pytest.raises(ValueError):
        _objection(blocker_class=BlockerClass.HARD, status=ObjectionStatus.CLEARED)


def test_hard_objection_can_be_superseded() -> None:
    o = _objection(blocker_class=BlockerClass.HARD, status=ObjectionStatus.SUPERSEDED)
    assert o.status == ObjectionStatus.SUPERSEDED


def test_overridable_objection_can_be_cleared_with_an_answer() -> None:
    o = _objection(
        blocker_class=BlockerClass.OVERRIDABLE,
        status=ObjectionStatus.CLEARED,
        answer_text="Reviewed and accepted the variance.",
        answered_by="officer-1",
        answered_at="2026-12-02T10:00:00Z",
    )
    assert o.status == ObjectionStatus.CLEARED


def test_cleared_without_an_answer_is_rejected() -> None:
    with pytest.raises(ValueError, match="requires answer_text"):
        _objection(blocker_class=BlockerClass.OVERRIDABLE, status=ObjectionStatus.CLEARED)


def test_cleared_with_partial_answer_is_rejected() -> None:
    with pytest.raises(ValueError, match="requires answer_text"):
        _objection(
            blocker_class=BlockerClass.OVERRIDABLE,
            status=ObjectionStatus.CLEARED,
            answer_text="ok",
        )


def test_raised_by_is_required_and_may_differ_from_owner_agent() -> None:
    o = _objection(raised_by=AgentName.CHALLENGER, owner_agent=AgentName.FRAUD)
    assert o.raised_by == AgentName.CHALLENGER
    assert o.owner_agent == AgentName.FRAUD


def test_raised_by_missing_is_rejected() -> None:
    fields = {
        "objection_id": _OBJECTION_ID,
        "code": "AGENT_FAILED",
        "severity": "HIGH",
        "blocker_class": BlockerClass.OVERRIDABLE,
        "owner_agent": AgentName.FRAUD,
        "summary": "x",
        "status": ObjectionStatus.OPEN,
        "ev_ids": (),
    }
    with pytest.raises(ValueError):
        Objection.model_validate(fields)


def test_objection_defaults_to_rule_origin_pre_cam_observed() -> None:
    o = _objection()
    assert o.origin == "RULE" and o.phase == "PRE_CAM" and o.basis.value == "OBSERVED"


def test_llm_origin_objection_with_valid_shape_accepted() -> None:
    o = _objection(
        origin="LLM",
        severity="MEDIUM",
        blocker_class=BlockerClass.OVERRIDABLE,
        basis="INFERRED",
        checklist_item_id="challenger_critique",
    )
    assert o.origin == "LLM"


def test_llm_origin_objection_with_high_severity_rejected() -> None:
    with pytest.raises(ValueError, match="severity"):
        _objection(
            origin="LLM",
            severity="HIGH",
            blocker_class=BlockerClass.OVERRIDABLE,
            basis="INFERRED",
        )


def test_llm_origin_objection_with_hard_blocker_rejected() -> None:
    with pytest.raises(ValueError, match="OVERRIDABLE"):
        _objection(
            origin="LLM",
            severity="MEDIUM",
            blocker_class=BlockerClass.HARD,
            basis="INFERRED",
            status=ObjectionStatus.OPEN,
        )


def test_llm_origin_objection_without_inferred_basis_rejected() -> None:
    with pytest.raises(ValueError, match="INFERRED"):
        _objection(
            origin="LLM",
            severity="MEDIUM",
            blocker_class=BlockerClass.OVERRIDABLE,
            basis="OBSERVED",
        )


def test_rule_origin_objection_may_have_any_basis() -> None:
    o = _objection(origin="RULE", basis="CALCULATED")
    assert o.basis.value == "CALCULATED"
